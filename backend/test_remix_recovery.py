"""Recuperación explícita: integridad y entrega del lote sin otra inferencia."""
import copy
import json
import sqlite3
import sys
import tempfile
import time
import unittest
from array import array
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI
from pydub import AudioSegment
from pydub.generators import Sine
from config import AppSettings
from mixer_service import MixerService
from music_service import STATUS_SUCCEEDED, EngineStatus, GeneratedTrack, MusicService
from remix_project import RemixProjectRequest, RemixProjectRuntime, project_generation, timeline_plan
from remix_recovery import (RECEIPT_NAME, atomic_json, build_receipt, file_digest,
                            receipt_digest, validate_receipt, work_directory)


class DownloadedRemixTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._cleanup_temp)
        self.settings = AppSettings()
        self.settings.paths.outputs_dir = self.temp.name
        self.music = MusicService(self.settings)
        self.work = work_directory(self.settings.outputs_dir, "interrupted-job")
        self.work.mkdir(parents=True)
        self.source = Path(self.temp.name) / "source.wav"
        self.audio = Sine(220).to_audio_segment(duration=2000).set_channels(2)
        self.audio.export(self.source, format="wav").close()
        self.groups = {item["id"]: "keep" for item in self.settings.remix.groups}
        self.groups.update(drums="transform", bass="transform", other="transform")
        # El fixture simula un lote de 2 ya descargado: lo pide explícito para
        # no depender del nuevo defecto de 1 (2026-12-07).
        self.request = RemixProjectRequest(source_name=self.source.name, source_kind="upload",
            prompt="Original prompt", scope="groups", groups=self.groups,
            batch_size=2, duration_seconds=4, transition_seconds=0.1)
        self.originals = {}
        for key in self.groups:
            path = self.work / f"tempo-{key}.wav"
            self.audio.export(path, format="wav").close()
            self.originals[key] = path
        engine_source = self.work / "material-a-transformar.wav"
        self.audio.export(engine_source, format="wav").close()
        self.generated = []
        for index, seed in enumerate((8123, 7429)):
            path = self.work / f"variante-{index + 1}.wav"
            self.audio.export(path, format="wav").close()
            self.generated.append((path, GeneratedTrack(file=f"/v1/audio?path=real-{index}.wav",
                prompt=self.request.prompt, seed=seed, seed_origin="engine.seed_value",
                metas={"bpm": 120})))
        digest = file_digest(self.source)
        self.job = {"job_id": "interrupted-job", "status": "failed", "phase": "Interrumpido",
            "error": "Interrumpido: la API se reinició antes de terminar",
            "project": self.request.model_dump(), "source_digest": digest,
            "engine_task_id": "real-task", "events": [], "pending_material": [],
            "started": time.monotonic(), "created_at": "2026-10-15T00:00:00+00:00",
            "operations": {"source_digest": digest,
                "timeline": timeline_plan(self.request, 2, self.settings)},
            "effective_parameters": self.music.build_payload(project_generation(
                self.request, engine_source, None, self.settings))}
        self.receipt = build_receipt(self.job, self.source, None, self.request, 2,
                                    self.settings, self.generated, self.originals)
        self.job["operations"]["downloaded_batch_sha256"] = receipt_digest(self.receipt)

    def _cleanup_temp(self):
        """Limpia el directorio temporal reintentando si Windows bloquea archivos."""
        import time as _time
        for _attempt in range(5):
            try:
                self.temp.cleanup()
                return
            except PermissionError:
                _time.sleep(0.1)
        try:
            self.temp.cleanup()
        except PermissionError:
            pass

    async def validate(self, receipt=None):
        return await validate_receipt(receipt or self.receipt, self.job, self.source, None,
                                      self.request, 2, self.settings, self.music)

    async def test_roundtrip_atomic_receipt_preserves_real_seeds(self):
        atomic_json(self.work / RECEIPT_NAME, self.receipt)
        receipt = json.loads((self.work / RECEIPT_NAME).read_text(encoding="utf-8"))
        generated, originals = await self.validate(receipt)
        self.assertEqual([track.seed for _path, track in generated], [8123, 7429])
        self.assertEqual(originals, self.originals)
        self.assertFalse((self.work / (RECEIPT_NAME + ".tmp")).exists())

    async def test_corrupt_wav_source_or_prepared_group_rejected(self):
        for path in (self.generated[0][0], self.source, self.originals["vocals"]):
            original = path.read_bytes()
            path.write_bytes(original + b"changed")
            with self.subTest(path=path.name), self.assertRaises(ValueError):
                await self.validate()
            path.write_bytes(original)

    async def test_incomplete_batch_repeated_variant_and_escaped_path_rejected(self):
        candidates = []
        missing = copy.deepcopy(self.receipt)
        missing["tracks"].pop()
        candidates.append(missing)
        repeated = copy.deepcopy(self.receipt)
        repeated["tracks"][1] = repeated["tracks"][0]
        candidates.append(repeated)
        escaped = copy.deepcopy(self.receipt)
        escaped["tracks"][0]["path"] = "../outside.wav"
        candidates.append(escaped)
        for receipt in candidates:
            self.job["operations"]["downloaded_batch_sha256"] = receipt_digest(receipt)
            with self.assertRaises(ValueError):
                await self.validate(receipt)

    async def test_cancelled_and_published_jobs_rejected_without_changes(self):
        for overrides in ({"cancelled": True}, {"error": "Cancelado por el usuario"},
                          {"status": "succeeded"}, {"result": {"variants": ["existing.mp3"]}}):
            saved = copy.deepcopy(self.job)
            self.job.update(overrides)
            before = copy.deepcopy(self.job)
            with self.assertRaises(ValueError):
                await self.validate()
            self.assertEqual(self.job, before)
            self.job = saved

    async def test_changed_job_parameters_request_or_timeline_rejected(self):
        for field in ("engine_task_id", "effective_parameters", "project", "operations"):
            saved = copy.deepcopy(self.job)
            if field == "engine_task_id":
                self.job[field] = "another-task"
            elif field == "effective_parameters":
                self.job[field]["guidance_scale"] += 1
            elif field == "project":
                self.job[field]["duration_seconds"] = 9
            else:
                self.job[field]["timeline"]["target_duration_seconds"] = 9
            with self.subTest(field=field), self.assertRaises(ValueError):
                await self.validate()
            self.job = saved

    async def test_valid_hash_does_not_hide_wrong_natural_duration(self):
        path = self.generated[0][0]
        self.audio[:1000].export(path, format="wav").close()
        self.receipt["tracks"][0]["sha256"] = file_digest(path)
        self.job["operations"]["downloaded_batch_sha256"] = receipt_digest(self.receipt)
        with self.assertRaisesRegex(ValueError, "Duración natural"):
            await self.validate()

    async def test_changed_metadata_alone_rejected_by_history_anchor(self):
        for key, value in (("seed", 999), ("seed_origin", "invented"), ("file", "other.wav")):
            receipt = copy.deepcopy(self.receipt)
            receipt["tracks"][0]["track"][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "anclado"):
                await self.validate(receipt)

    async def test_missing_history_anchor_is_not_trusted(self):
        del self.job["operations"]["downloaded_batch_sha256"]
        with self.assertRaisesRegex(ValueError, "anclado"):
            await self.validate()

    def runtime(self, published):
        def unique(stem, suffix):
            return Path(self.temp.name) / f"published-{len(published)}{suffix}"

        def publish(source, output, task_type, **ficha):
            published.append((output, ficha))

        return RemixProjectRuntime(FastAPI(), self.music, self.settings, {}, {},
            lambda *_: self.source, lambda: None, lambda *_: None, lambda job: job,
            lambda job, event: job.update(phase=event), lambda: None,
            unique, lambda raw, fallback: raw or fallback, publish,
            lambda path: None, lambda: "2026-10-15T00:00:01+00:00", lambda job: None)

    def continuation(self, primer_intento_mudo=False):
        """El cover ya descargado no se repite. Lo que sobra pide un repaint del final.

        El motor fake devuelve pulso real a 160 BPM (bombo de 100 ms cada
        375 ms), como el SFT en un sorteo con pulso. Con primer_intento_mudo
        cada segunda muestra vuelve a salir muda (seno plano) para
        ejercitar los reintentos de B8b.
        """
        submitted = []

        async def submit(generation):
            submitted.append(generation)
            return (f"cont-{len(submitted)}", "queued")

        async def wait(task_id, on_update=None):
            return EngineStatus(task_id=task_id, status=STATUS_SUCCEEDED, tracks=[
                GeneratedTrack(file=f"/v1/audio?path={task_id}.wav", prompt=self.request.prompt,
                               seed=1, seed_origin="engine.seed")])

        async def download(_remote, path):
            # El motor real devuelve el audio completo hasta el fin del trozo
            # pintado (incluido el margen de cola de B8 que se recorta después).
            # El cribado previo puede pedir un cover de reemplazo; su duración
            # procede de la petición o del WAV real, nunca de repaint_end.
            generation = submitted[-1]
            if generation.task_type == "repaint":
                self.assertIsNotNone(generation.repaint_end)
                segundos = generation.repaint_end
            elif generation.task_type == "cover":
                if generation.duration_seconds is not None:
                    segundos = generation.duration_seconds
                else:
                    with Path(generation.source_path).open("rb") as source_audio:
                        segundos = AudioSegment.from_file(source_audio).duration_seconds
            else:
                raise AssertionError(f"Tarea inesperada en el arnés de recuperación: {generation.task_type}")
            rate = self.settings.remix.sample_rate
            mudo = primer_intento_mudo and len(submitted) % 2 == 1
            periodo = 60.0 / 160.0
            muestras = array("f")
            for frame in range(round(segundos * rate)):
                if mudo:
                    value = 0.1
                else:
                    value = 0.6 if (frame / rate) % periodo < 0.10 else 0.04
                muestras.extend((value, value))
            MixerService._write_float_wav(path, muestras, rate, 2)
            return path

        return submitted, submit, wait, download

    async def test_finish_reuses_downloaded_cover_and_repeats_without_inference(self):
        published = []
        runtime = self.runtime(published)
        manifest = {"groups": [{"id": key, "file_name": path.name} for key, path in self.originals.items()]}
        before = copy.deepcopy(self.job["project"])
        submitted, submit, wait, download = self.continuation()
        with patch.object(self.music, "submit", new=submit), \
                patch.object(self.music, "wait", new=wait), \
                patch.object(self.music, "download", new=download), \
                patch.object(runtime, "_groups", new=AsyncMock(return_value=manifest)):
            await runtime.finish_downloaded(self.job, self.source, None, self.request, 2, self.receipt)
        self.assertEqual(submitted, [])
        self.assertEqual(self.job["status"], "succeeded", self.job.get("error"))
        self.assertEqual(self.job["project"], before)
        self.assertEqual(len(published), 2)
        self.assertEqual([item[1]["seed"] for item in published], [8123, 7429])
        for path, ficha in published:
            self.assertAlmostEqual(await self.music.verify_audio(path) / 1000, 4, places=2)
            self.assertEqual(ficha["project"], before)
            self.assertEqual(ficha["arrangement"]["method"], "repeat_crossfade")
            self.assertGreater(ficha["arrangement"]["repetitions"], 0)

    def legacy_continuation(self):
        """R17/B8b conservan su contrato para recibos del método anterior a R19."""
        plan = self.job["operations"]["timeline"]
        plan.update(method="continue_bed", transition_seconds=0.0)
        if self.request.repeat_start is None:
            plan.update(mapped_repeat_start=None, mapped_repeat_end=None)
        self.receipt = build_receipt(self.job, self.source, None, self.request, 2,
                                    self.settings, self.generated, self.originals)
        self.job["operations"]["downloaded_batch_sha256"] = receipt_digest(self.receipt)

    async def test_grooveless_chunk_asks_a_new_sample_with_another_seed(self):
        """B8b: un trozo sin pulso se vuelve a sortear con semilla nueva."""
        self.legacy_continuation()
        published = []
        runtime = self.runtime(published)
        manifest = {"groups": [{"id": key, "file_name": path.name} for key, path in self.originals.items()]}
        submitted, submit, wait, download = self.continuation(primer_intento_mudo=True)
        with patch.object(self.music, "submit", new=submit), \
                patch.object(self.music, "wait", new=wait), \
                patch.object(self.music, "download", new=download), \
                patch.object(runtime, "_groups", new=AsyncMock(return_value=manifest)):
            await runtime.finish_downloaded(self.job, self.source, None, self.request, 2, self.receipt)
        self.assertEqual(self.job["status"], "succeeded", self.job.get("error"))
        # Cada variante pidió dos muestras: la primera muda, la segunda con pulso.
        self.assertEqual(len(submitted), 4)
        self.assertEqual([item.seed for item in submitted], [8123, 8124, 7429, 7430])
        self.assertEqual(len(published), 2)
        for path, ficha in published:
            self.assertAlmostEqual(await self.music.verify_audio(path) / 1000, 4, places=2)

    async def test_failure_of_second_export_does_not_publish_first_variant(self):
        published = []
        runtime = self.runtime(published)
        manifest = {"groups": [{"id": key, "file_name": path.name} for key, path in self.originals.items()]}
        calls = 0

        def fail_on_second_export(path):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("Real second-stage failure")
            return None

        runtime.measure_bpm = fail_on_second_export
        _submitted, submit, wait, download = self.continuation()
        with patch.object(self.music, "submit", new=submit), \
                patch.object(self.music, "wait", new=wait), \
                patch.object(self.music, "download", new=download), \
                patch.object(runtime, "_groups", new=AsyncMock(return_value=manifest)):
            await runtime.finish_downloaded(self.job, self.source, None, self.request, 2, self.receipt)
        self.assertEqual(self.job["status"], "failed")
        self.assertEqual(published, [])
        self.assertEqual(self.job["error"], "Real second-stage failure")

    def prepare_downloaded_pulse(self):
        """Estos escenarios parten de un cover con bombo físico al BPM pedido.

        El seno plano de la fixture genérica dispara legítimamente el cribado
        B8c y añade un cover antes de lo que estos tests estudian: continuación
        y publicación. Se construye el pulso antes de anclar hashes/recibo; el
        cribado se ejecuta de verdad y los conteos de reintentos siguen intactos.
        Los tests de continuación muda y detector incierto se conservan.
        """
        self.assertIsNotNone(self.request.bpm)
        duration_ms = len(self.audio)
        pulse = Sine(60, sample_rate=self.settings.remix.sample_rate).to_audio_segment(
            duration=100, volume=-3).fade_out(100).set_channels(2)
        audio = AudioSegment.silent(duration=duration_ms,
                                    frame_rate=self.settings.remix.sample_rate).set_channels(2)
        beat_ms = 60000.0 / self.request.bpm
        beat = 0
        while round(beat * beat_ms) < duration_ms:
            audio = audio.overlay(pulse, position=round(beat * beat_ms))
            beat += 1
        for path, _track in self.generated:
            audio.export(path, format="wav").close()

    async def finish_tempo_extension(self, final_groove):
        """Ejecuta recuperación, mezcla, continuación y MP3 reales con sample corto.

        Solo el motor, la separación y el detector se controlan: la política
        ante sus lecturas y todos los pasos DSP pertenecen al runtime real.
        """
        self.request = self.request.model_copy(update={
            "bpm": 120, "source_bpm": 120, "repeat_start": 0.25, "repeat_end": 1.5})
        self.prepare_downloaded_pulse()
        self.job["project"] = self.request.model_dump()
        self.job["operations"]["timeline"] = timeline_plan(self.request, 2, self.settings)
        self.job["effective_parameters"] = self.music.build_payload(project_generation(
            self.request, self.work / "material-a-transformar.wav", None, self.settings))
        self.legacy_continuation()
        published, measured_paths = [], []
        runtime = self.runtime(published)
        manifest = {"groups": [{"id": key, "file_name": path.name}
                               for key, path in self.originals.items()]}
        submitted, submit, wait, download = self.continuation()

        def measure(path, **_options):
            measured_paths.append(path.name)
            if path.name.startswith("mezcla-"):
                return {"bpm": 120.7, "confidence": 0.417}
            if isinstance(final_groove, Exception):
                raise final_groove
            return final_groove

        with patch.object(self.music, "submit", new=submit), \
                patch.object(self.music, "wait", new=wait), \
                patch.object(self.music, "download", new=download), \
                patch.object(runtime, "_groups", new=AsyncMock(return_value=manifest)), \
                patch("remix_project.detect_groove", side_effect=measure):
            await runtime.finish_downloaded(self.job, self.source, None, self.request, 2, self.receipt)
        return published, submitted, measured_paths

    async def finish_uncertain_mix(self, final_groove):
        """Recorrido completo con la medición de la mezcla siempre incierta.

        Es el recorrido del trabajo 8094eccf (decisión 2026-10-19): la mezcla no
        tiene pulso fiable, el cuadre de bombo tampoco lo resuelve y el trabajo
        se entrega con su aviso en vez de morir. Solo el motor, la separación y
        el detector se controlan: la política ante sus lecturas y todos los
        pasos DSP pertenecen al runtime real.
        """
        self.request = self.request.model_copy(update={
            "bpm": 120, "source_bpm": 120, "repeat_start": 0.25, "repeat_end": 1.5})
        self.prepare_downloaded_pulse()
        self.job["project"] = self.request.model_dump()
        self.job["operations"]["timeline"] = timeline_plan(self.request, 2, self.settings)
        self.job["effective_parameters"] = self.music.build_payload(project_generation(
            self.request, self.work / "material-a-transformar.wav", None, self.settings))
        self.receipt = build_receipt(self.job, self.source, None, self.request, 2,
                                    self.settings, self.generated, self.originals)
        self.job["operations"]["downloaded_batch_sha256"] = receipt_digest(self.receipt)
        published, measured_paths = [], []
        runtime = self.runtime(published)
        manifest = {"groups": [{"id": key, "file_name": path.name}
                               for key, path in self.originals.items()]}
        submitted, submit, wait, download = self.continuation()
        error = ValueError("El groove es incierto: el período elegido no destaca "
                           "sobre los tempos vecinos")

        def measure(path, **_options):
            measured_paths.append(path.name)
            if path.name.startswith("exportada-"):
                if isinstance(final_groove, Exception):
                    raise final_groove
                return final_groove
            # La mezcla y todo lo demás: el detector nunca se fía.
            raise error

        with patch.object(self.music, "submit", new=submit), \
                patch.object(self.music, "wait", new=wait), \
                patch.object(self.music, "download", new=download), \
                patch.object(runtime, "_groups", new=AsyncMock(return_value=manifest)), \
                patch("remix_project.detect_groove", side_effect=measure):
            await runtime.finish_downloaded(self.job, self.source, None, self.request, 2, self.receipt)
        return published, submitted, measured_paths

    async def test_uncertain_extension_with_short_sample_preserves_continuation_and_base_tempo(self):
        error = ValueError("El groove es incierto: el período elegido no destaca sobre los tempos vecinos")
        published, submitted, measured_paths = await self.finish_tempo_extension(error)
        self.assertEqual(self.job["status"], "succeeded", self.job.get("error"))
        self.assertEqual(len(published), 2)
        # Cada trozo pidió tres muestras: el detector parcheado no se fía de
        # ninguna, y B8b agota sus reintentos antes de continuar.
        self.assertEqual(len(submitted), 6)
        self.assertEqual(measured_paths, ["mezcla-1.wav",
                                          "continuacion-1-1-1-pulso.wav",
                                          "continuacion-1-1-2-pulso.wav",
                                          "continuacion-1-1-3-pulso.wav",
                                          "exportada-1.mp3", "mezcla-2.wav",
                                          "continuacion-2-1-1-pulso.wav",
                                          "continuacion-2-1-2-pulso.wav",
                                          "continuacion-2-1-3-pulso.wav",
                                          "exportada-2.mp3"])
        self.assertTrue(any("base verificada" in notice for notice in self.job["warnings"]))
        self.assertFalse(any("repitió" in notice for notice in self.job["warnings"]))
        for path, ficha in published:
            self.assertGreater(path.stat().st_size, 0)
            self.assertAlmostEqual(await self.music.verify_audio(path) / 1000, 4, places=2)
            arrangement = ficha["arrangement"]
            self.assertEqual(arrangement["method"], "continue_bed")
            self.assertEqual(arrangement["repetitions"], 0)
            self.assertEqual(len(arrangement["chunks"]), 1)
            self.assertEqual(arrangement["sample"], {
                "placed": True, "at_seconds": 2.0, "seconds": 1.25,
                "source_start_seconds": 0.25, "source_end_seconds": 1.5})
            operations = ficha["operations"]
            self.assertEqual(operations["timeline"]["method"], "continue_bed")
            self.assertEqual(operations["timeline"]["mapped_repeat_start"], 0.25)
            self.assertEqual(operations["timeline"]["mapped_repeat_end"], 1.5)
            self.assertEqual(operations["timeline"]["final_tempo_verification"], "uncertain_after_extension")
            self.assertEqual(operations["timeline"]["final_tempo_verification_error"], str(error))
            self.assertEqual(operations["tempo_after"], operations["tempo_before"])
            self.assertEqual(ficha["bpm_measured"], 120.7)
            self.assertEqual(ficha["bpm_confidence"], 0.417)

    async def test_conclusive_extension_outside_tolerance_fails_without_publication(self):
        final_bpm = self.request.bpm or 120
        final_bpm += self.settings.remix.tempo_verify_tolerance_bpm + 1
        published, submitted, measured_paths = await self.finish_tempo_extension(
            {"bpm": final_bpm, "confidence": 0.417})
        self.assertEqual(self.job["status"], "failed")
        self.assertIn(f"El BPM final medido {final_bpm:g} no cumple el pedido 120", self.job["error"])
        self.assertEqual(published, [])
        # El detector informa pulso con confianza en la región del trozo, así
        # que el cribado lo acepta a la primera; R11 es quien rechaza el BPM.
        self.assertEqual(len(submitted), 1)
        self.assertEqual(measured_paths, ["mezcla-1.wav",
                                          "continuacion-1-1-1-pulso.wav",
                                          "exportada-1.mp3"])

    async def test_conclusive_extension_within_tolerance_uses_final_measurement(self):
        published, submitted, _measured_paths = await self.finish_tempo_extension(
            {"bpm": 121.4, "confidence": 0.3})
        self.assertEqual(self.job["status"], "succeeded", self.job.get("error"))
        self.assertEqual(len(published), 2)
        self.assertEqual(len(submitted), 2)
        for path, ficha in published:
            self.assertGreater(path.stat().st_size, 0)
            self.assertAlmostEqual(await self.music.verify_audio(path) / 1000, 4, places=2)
            self.assertEqual(ficha["bpm_measured"], 121.4)
            self.assertEqual(ficha["bpm_confidence"], 0.3)
            self.assertNotIn("final_tempo_verification", ficha["operations"]["timeline"])
            self.assertEqual(ficha["arrangement"]["method"], "continue_bed")

    async def test_uncertain_mix_delivers_both_variants_with_the_honest_notice(self):
        error = ValueError("El groove es incierto: el período elegido no destaca sobre los tempos vecinos")
        published, submitted, measured_paths = await self.finish_uncertain_mix(error)
        self.assertEqual(self.job["status"], "succeeded", self.job.get("error"))
        self.assertEqual(len(published), 2)
        # R19 repite PCM sin generación, incluso con groove incierto.
        self.assertEqual(submitted, [])
        self.assertIn("mezcla-1.wav", measured_paths)
        notices = self.job["warnings"]
        self.assertTrue(any("no se ajustó al BPM pedido" in notice for notice in notices))
        self.assertTrue(any("no queda garantizado" in notice for notice in notices))
        for path, ficha in published:
            self.assertGreater(path.stat().st_size, 0)
            self.assertAlmostEqual(await self.music.verify_audio(path) / 1000, 4, places=2)
            timeline = ficha["operations"]["timeline"]
            self.assertEqual(timeline["tempo_verification"], "uncertain_at_mix")
            self.assertEqual(timeline["final_tempo_verification"], "uncertain_at_mix")
            self.assertIsNone(timeline["beat_clock_bpm"])
            self.assertEqual(timeline["beat_clock_origin"], "unverified_uncertain_groove")
            self.assertEqual(timeline["target_bpm"], 120)
            self.assertEqual(ficha["arrangement"]["seam_method"], "selected_interval_crossfade")
            self.assertIsNone(ficha["operations"]["tempo_after"])
            self.assertNotIn("bpm_measured", ficha)

    async def test_uncertain_mix_delivers_even_when_the_final_measurement_falls_outside_tolerance(self):
        out_of_tolerance = 120 + self.settings.remix.tempo_verify_tolerance_bpm + 1
        published, _submitted, _measured = await self.finish_uncertain_mix(
            {"bpm": out_of_tolerance, "confidence": 0.3})
        self.assertEqual(self.job["status"], "succeeded", self.job.get("error"))
        self.assertEqual(len(published), 2)
        notices = self.job["warnings"]
        self.assertTrue(any("no queda garantizado" in notice for notice in notices))
        for path, ficha in published:
            self.assertGreater(path.stat().st_size, 0)
            # La medición real se informa tal cual; el aviso dice que el pedido
            # no está garantizado y no se reclama cumplimiento de tolerancia.
            self.assertEqual(ficha["bpm_measured"], out_of_tolerance)
            self.assertEqual(ficha["operations"]["timeline"]["tempo_verification"], "uncertain_at_mix")

    async def test_prepublication_guard_prevents_a_partial_delivery(self):
        published = []
        runtime = self.runtime(published)
        manifest = {"groups": [{"id": key, "file_name": path.name} for key, path in self.originals.items()]}

        def changed_history():
            raise ValueError("History changed before publication")

        _submitted, submit, wait, download = self.continuation()
        with patch.object(self.music, "submit", new=submit), \
                patch.object(self.music, "wait", new=wait), \
                patch.object(self.music, "download", new=download), \
                patch.object(runtime, "_groups", new=AsyncMock(return_value=manifest)):
            await runtime.finish_downloaded(self.job, self.source, None, self.request, 2,
                                            self.receipt, before_publish=changed_history)
        self.assertEqual(self.job["status"], "failed")
        self.assertEqual(published, [])
        self.assertEqual(self.job["error"], "History changed before publication")

    async def test_normal_download_saves_anchored_receipt_before_postprocessing_failure(self):
        from music_service import EngineStatus, STATUS_SUCCEEDED
        runtime = self.runtime([])
        self.job["provenance"] = {}
        manifest = {"groups": [{"id": key, "file_name": path.name} for key, path in self.originals.items()]}
        status = EngineStatus(task_id="real-task", status=STATUS_SUCCEEDED,
                              tracks=[track for _path, track in self.generated])

        async def downloaded(_remote, path):
            return path

        with patch.object(self.music, "submit", new=AsyncMock(return_value=("real-task", "queued"))), \
                patch.object(self.music, "wait", new=AsyncMock(return_value=status)), \
                patch.object(self.music, "download", new=downloaded), \
                patch.object(runtime, "_groups", new=AsyncMock(side_effect=[manifest, RuntimeError("postprocessing failure")])):
            await runtime.run(self.job, self.source, None, self.request, 2)
        saved = json.loads((self.work / RECEIPT_NAME).read_text(encoding="utf-8"))
        self.assertEqual(self.job["status"], "failed")
        self.assertEqual(self.job["operations"]["downloaded_batch_sha256"], receipt_digest(saved))
        self.assertEqual([entry["track"]["seed"] for entry in saved["tracks"]], [8123, 7429])

    async def test_explicit_batch_is_downloaded_recovered_and_published_in_full(self):
        """El payload, el recibo y la entrega usan el lote elegido, no el default."""
        for batch in (1, 3):
            with self.subTest(batch=batch):
                request = self.request.model_copy(update={"batch_size": batch})
                published = []
                runtime = self.runtime(published)
                job = copy.deepcopy(self.job)
                job.update(project=request.model_dump(), provenance={}, result=None)
                manifest = {"groups": [{"id": key, "file_name": path.name}
                                       for key, path in self.originals.items()]}
                tracks = [GeneratedTrack(file=f"/v1/audio?path=batch-{index}.wav", seed=900 + index,
                                         seed_origin="engine.seed") for index in range(batch)]
                status = EngineStatus(task_id="explicit-batch", status=STATUS_SUCCEEDED, tracks=tracks)
                sent = []

                async def submit(generation):
                    sent.append(self.music.build_payload(generation))
                    return "explicit-batch", "queued"

                async def download(_remote, path):
                    self.audio.export(path, format="wav").close()
                    return path

                with patch.object(self.music, "submit", new=submit), \
                        patch.object(self.music, "wait", new=AsyncMock(return_value=status)), \
                        patch.object(self.music, "download", new=download), \
                        patch.object(runtime, "_groups", new=AsyncMock(return_value=manifest)):
                    await runtime.run(job, self.source, None, request, 2)
                self.assertEqual(job["status"], "succeeded", job.get("error"))
                self.assertEqual([entry["batch_size"] for entry in sent], [batch])
                self.assertEqual(len(published), batch)
                self.assertEqual(len(job["result"]["variants"]), batch)
                receipt = json.loads((self.work / RECEIPT_NAME).read_text(encoding="utf-8"))
                self.assertEqual(len(receipt["tracks"]), batch)
                self.assertEqual(receipt["context"]["effective_parameters"]["batch_size"], batch)
                interrupted = copy.deepcopy(job)
                interrupted.update(status="failed", result=None,
                                   error="Interrumpido: la API se reinició antes de terminar")
                recovered, _originals = await validate_receipt(
                    receipt, interrupted, self.source, None, request, 2, self.settings, self.music)
                self.assertEqual(len(recovered), batch)
                for output, ficha in published:
                    self.assertGreater(output.stat().st_size, 0)
                    self.assertAlmostEqual(await self.music.verify_audio(output) / 1000, 4, places=2)
                    self.assertEqual(ficha["effective_parameters"]["batch_size"], batch)

    async def test_replacement_seed_uses_the_explicit_batch_stride(self):
        request = self.request.model_copy(update={"batch_size": 3, "seed": 42})
        runtime = self.runtime([])
        path = self.generated[0][0]
        status = EngineStatus(task_id="replacement", status=STATUS_SUCCEEDED,
                              tracks=[GeneratedTrack(file="/v1/audio?path=replacement.wav", seed=45)])

        async def download(_remote, output):
            self.audio.export(output, format="wav").close()
            return output

        submit = AsyncMock(return_value=("replacement", "queued"))
        with patch.object(self.music, "submit", new=submit), \
                patch.object(self.music, "wait", new=AsyncMock(return_value=status)), \
                patch.object(self.music, "download", new=download):
            _path, _track, payload = await runtime._replace_unmeasured_variant(
                self.job, request, self.work, 0, path, self.source, None, 2, 1, self.settings.remix)
        self.assertEqual(payload["seed"], 45)
        self.assertEqual(payload["batch_size"], 1)
        self.assertEqual(submit.await_args.args[0].seed, 45)

    async def test_legacy_cache_binds_task_real_metadata_and_wav_hash(self):
        from scripts.complete_downloaded_remix import legacy_receipt
        cache_root = Path(self.temp.name) / "cache"
        cache = cache_root / "local_redis" / "cache.db"
        cache.parent.mkdir(parents=True)
        audio_root = cache_root / "tmp" / "api_audio"
        audio_root.mkdir(parents=True)
        entries = []
        parameters = self.job["effective_parameters"]
        for index, (path, track) in enumerate(self.generated):
            remote = audio_root / path.name
            remote.write_bytes(path.read_bytes())
            entries.append({"file": "/v1/audio?" + urlencode({"path": str(remote)}), "status": 1,
                "prompt": self.request.prompt, "lyrics": parameters["lyrics"],
                "seed_value": "8123,7429", "metas": {"bpm": 120},
                "dit_model": parameters["model"], "lm_model": parameters["lm_model_path"]})
        with sqlite3.connect(cache) as connection:
            connection.execute("CREATE TABLE Cache (key TEXT, mode INTEGER, filename TEXT, value TEXT)")
            connection.execute("INSERT INTO Cache VALUES (?, 1, NULL, ?)",
                ("ace_step_v1.5_real-task", json.dumps(entries)))
        self.job["operations"]["prepared_groups"] = {key: str(path) for key, path in self.originals.items()}
        receipt, raw = legacy_receipt(cache, self.job, self.source, None, self.request, 2, self.settings)
        self.assertEqual([entry["track"]["seed"] for entry in receipt["tracks"]], [8123, 7429])
        self.assertEqual(raw, entries)
        self.generated[0][0].write_bytes(b"corrupt local wav")
        with self.assertRaisesRegex(ValueError, "byte por byte"):
            legacy_receipt(cache, self.job, self.source, None, self.request, 2, self.settings)

    async def test_offline_process_guard_distinguishes_musicia_from_other_main(self):
        from scripts import complete_downloaded_remix as cli
        other = {"ProcessId": 999999, "CommandLine": "C:\\ComfyUI\\python.exe main.py",
                 "ExecutablePath": "C:\\ComfyUI\\python.exe"}
        with patch.object(cli.socket, "socket") as sockets, patch.object(cli.subprocess, "run") as query:
            sockets.return_value.__enter__.return_value.connect_ex.return_value = 1
            query.return_value = SimpleNamespace(stdout=json.dumps([other]))
            self.assertEqual(cli.require_offline(self.settings)["conflicting_processes"], [])
            for command_line, executable in (
                    (f'python "{cli.ROOT / "backend" / "main.py"}"', "C:\\Python\\python.exe"),
                    ("python main.py", str(cli.ROOT / "backend" / "venv" / "Scripts" / "python.exe")),
                    ("python -m acestep.api_server", str(cli.ROOT / "vendor" / "ACE-Step-1.5" / ".venv311" / "Scripts" / "python.exe")),
                    (f'python "{cli.ROOT / "scripts" / "complete_downloaded_remix.py"}"', "C:\\Python\\python.exe")):
                query.return_value = SimpleNamespace(stdout=json.dumps([{
                    "ProcessId": 999999, "CommandLine": command_line, "ExecutablePath": executable}]))
                with self.subTest(command_line=command_line), self.assertRaisesRegex(ValueError, "PID"):
                    cli.require_offline(self.settings)

    async def test_offline_guard_only_excludes_verified_venv_launcher_parent(self):
        from scripts import complete_downloaded_remix as cli
        executable = str(cli.ROOT / "backend" / "venv" / "Scripts" / "python.exe")
        arguments = [str(cli.ROOT / "scripts" / "complete_downloaded_remix.py"),
                     "--job-id", "same-job", "--report", "same-report.json"]
        parent_pid, current_pid = 87654, 87655
        parent = {"ProcessId": parent_pid, "ParentProcessId": 87653,
                  "ExecutablePath": executable,
                  "CommandLine": cli.subprocess.list2cmdline([executable] + arguments)}
        current = {"ProcessId": current_pid, "ParentProcessId": parent_pid,
                   "ExecutablePath": "C:\\Python\\python.exe",
                   "CommandLine": cli.subprocess.list2cmdline(["C:\\Python\\python.exe"] + arguments)}
        with patch.object(cli.socket, "socket") as sockets, patch.object(cli.subprocess, "run") as query, \
                patch.object(cli.os, "getpid", return_value=current_pid), \
                patch.object(cli.os, "getppid", return_value=parent_pid):
            sockets.return_value.__enter__.return_value.connect_ex.return_value = 1
            query.return_value = SimpleNamespace(stdout=json.dumps([parent, current]))
            cli.require_offline(self.settings)
            for changed in ({"ProcessId": parent_pid + 2},
                            {"ExecutablePath": "C:\\Other\\python.exe"},
                            {"CommandLine": cli.subprocess.list2cmdline([executable] + arguments + ["--execute"])},
                            {"CommandLine": cli.subprocess.list2cmdline([executable] +
                                [str(cli.ROOT / "scripts" / "complete_downloaded_remix.py"),
                                 "--job-id", "other-job", "--report", "same-report.json"])}):
                other = {**parent, **changed}
                query.return_value = SimpleNamespace(stdout=json.dumps([other, current]))
                with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, "PID"):
                    cli.require_offline(self.settings)


if __name__ == "__main__":
    unittest.main()
