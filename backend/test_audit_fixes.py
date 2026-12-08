"""Regresiones de la auditoría de código: nunca pisar ni publicar restos.

1. Una generación fallida o cancelada no deja MP3 truncados ni sin ficha.
2. Si otro flujo creó el nombre reservado, la generación numera: no sobrescribe.
3. Una separación fallida retira los stems a medias.
4. `guidance_scale` y el patrón llegan al motor también en modo reestilar.
5. La subida corta al superar el tope mientras lee, sin dejar restos.
6. `/music/audio/{name}` no sirve fichas ni directorios.
7. El DSP del remix respeta `remix.sample_rate` y no usa API privada de pydub.
8. Los candados DSP no se acumulan.
"""
from __future__ import annotations

import asyncio
import gc
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from weakref import WeakValueDictionary

from fastapi import HTTPException
from pydub import AudioSegment

import main
from music_service import STATUS_SUCCEEDED, EngineStatus, GeneratedTrack


class GenerationCleanupTest(unittest.TestCase):
    def _finalize(self, folder: Path, download):
        async def run():
            job = {
                "job_id": "cleanup", "status": "queued", "compute_active": True,
                "engine_active": True, "engine_task_id": "task", "events": [],
                "output_name": "created.mp3", "started": time.monotonic(),
            }
            result = EngineStatus(task_id="task", status=STATUS_SUCCEEDED,
                                  tracks=[GeneratedTrack(file="engine-audio.wav")])

            async def wait(*_args, **_kwargs):
                return result

            with patch.object(main, "jobs", {job["job_id"]: job}), \
                    patch.object(main, "remix_jobs", {}), \
                    patch.object(main, "separate_jobs", {}), \
                    patch.object(main.settings.paths, "outputs_dir", folder), \
                    patch.object(main, "HISTORY_FILE", folder / "history.json"), \
                    patch.object(main.music, "wait", new=wait), \
                    patch.object(main.music, "download", new=download), \
                    patch.object(main.music, "verify_audio", new=AsyncMock(return_value=1000)), \
                    patch.object(main, "_measure_bpm", new=lambda *_a: None):
                await main._finalize_generation(job["job_id"])
            return job

        return asyncio.run(run())

    def test_partial_download_leaves_no_mp3_and_no_ficha(self):
        async def download(_remote, destination):
            Path(destination).write_bytes(b"corte a medias")
            raise RuntimeError("conexión cortada")

        with tempfile.TemporaryDirectory(prefix="musicia-cleanup-") as name:
            folder = Path(name)
            job = self._finalize(folder, download)
            self.assertEqual(job["status"], "failed")
            self.assertEqual(list(folder.glob("*.mp3")), [])
            self.assertEqual(list(folder.glob("*.ficha.json")), [])

    def test_second_variant_failure_removes_the_first_published_variant(self):
        calls = {"n": 0}

        async def download(_remote, destination):
            calls["n"] += 1
            Path(destination).write_bytes(b"variante")
            if calls["n"] == 2:
                raise RuntimeError("falló la segunda variante")

        result = EngineStatus(task_id="task", status=STATUS_SUCCEEDED, tracks=[
            GeneratedTrack(file="a.wav"), GeneratedTrack(file="b.wav")])

        async def wait(*_args, **_kwargs):
            return result

        with tempfile.TemporaryDirectory(prefix="musicia-cleanup-") as name:
            folder = Path(name)
            job = {
                "job_id": "cleanup", "status": "queued", "compute_active": True,
                "engine_active": True, "engine_task_id": "task", "events": [],
                "output_name": "created.mp3", "started": time.monotonic(),
            }
            with patch.object(main, "jobs", {job["job_id"]: job}), \
                    patch.object(main, "remix_jobs", {}), \
                    patch.object(main, "separate_jobs", {}), \
                    patch.object(main.settings.paths, "outputs_dir", folder), \
                    patch.object(main, "HISTORY_FILE", folder / "history.json"), \
                    patch.object(main.music, "wait", new=wait), \
                    patch.object(main.music, "download", new=download), \
                    patch.object(main.music, "verify_audio", new=AsyncMock(return_value=1000)), \
                    patch.object(main, "_measure_bpm", new=lambda *_a: None):
                asyncio.run(main._finalize_generation(job["job_id"]))
            self.assertEqual(job["status"], "failed")
            self.assertEqual(list(folder.glob("*.mp3")), [])

    def test_taken_name_is_numbered_not_overwritten(self):
        async def download(_remote, destination):
            Path(destination).write_bytes(b"audio nuevo")

        with tempfile.TemporaryDirectory(prefix="musicia-cleanup-") as name:
            folder = Path(name)
            original = folder / "created.mp3"
            original.write_bytes(b"audio del usuario")
            job = self._finalize(folder, download)
            self.assertEqual(job["status"], "succeeded")
            self.assertEqual(original.read_bytes(), b"audio del usuario")
            self.assertEqual(job["output_name"], "created (2).mp3")
            self.assertTrue((folder / "created (2).mp3").is_file())


class SeparationCleanupTest(unittest.TestCase):
    def test_failed_separation_removes_partial_stems(self):
        async def run(folder: Path):
            job = {"job_id": "sep", "status": "queued", "events": [], "cancelled": False}

            def fake_separate(_source, _out_dir, _stem, _cancelled, _settings, targets=None):
                for path in targets.values():
                    Path(path).write_bytes(b"stem a medias")
                raise RuntimeError("demucs falló")

            with patch.object(main, "separate_jobs", {"sep": job}), \
                    patch.object(main, "remix_jobs", {}), \
                    patch.object(main, "jobs", {}), \
                    patch.object(main.settings.paths, "outputs_dir", folder), \
                    patch.object(main, "HISTORY_FILE", folder / "history.json"), \
                    patch.object(main.SeparatorService, "separate", new=fake_separate):
                await main._run_separate("sep", folder / "tema.mp3", "tema")
            return job

        with tempfile.TemporaryDirectory(prefix="musicia-sep-") as name:
            folder = Path(name)
            job = asyncio.run(run(folder))
            self.assertEqual(job["status"], "failed")
            self.assertEqual(list(folder.glob("*.mp3")), [])
            self.assertEqual(list(folder.glob("*.ficha.json")), [])


class AiRemixContractTest(unittest.TestCase):
    def _prepare(self, **overrides):
        request = main.AiRemixRequest(file_name="tema.mp3", prompt="techno", **overrides)
        return main._prepare_ai_generation(request, Path("tema.mp3"), {"bpm": 120, "duration_seconds": 30})

    def test_guidance_reaches_the_engine_in_restyle_mode(self):
        generation = self._prepare(guidance_scale=12.5)
        self.assertEqual(generation.guidance_scale, 12.5)

    def test_pattern_is_written_into_the_caption_in_restyle_mode(self):
        pattern = {"kick": [i % 2 == 0 for i in range(16)]}
        generation = self._prepare(pattern=pattern)
        self.assertIn("kick on every other step", generation.prompt)


class UploadLimitTest(unittest.TestCase):
    class _FakeUpload:
        def __init__(self, chunks, filename="tema.mp3", size=None):
            self._chunks, self.filename, self.size = list(chunks), filename, size

        async def read(self, _n):
            return self._chunks.pop(0) if self._chunks else b""

    def test_oversized_body_is_cut_while_reading_and_nothing_is_kept(self):
        async def run(folder):
            with patch.object(main, "_uploads_dir", lambda: folder), \
                    patch.object(main.settings.uploads, "max_bytes", 10), \
                    patch.object(main.settings.uploads, "chunk_bytes", 4):
                with self.assertRaises(HTTPException) as caught:
                    await main.audio_upload(self._FakeUpload([b"aaaa", b"aaaa", b"aaaa"]), False)
                self.assertEqual(caught.exception.status_code, 413)

        with tempfile.TemporaryDirectory(prefix="musicia-upload-") as name:
            folder = Path(name)
            asyncio.run(run(folder))
            self.assertEqual(list(folder.iterdir()), [])

    def test_declared_size_is_rejected_before_reading(self):
        async def run(folder):
            upload = self._FakeUpload([b"x"], size=999)
            with patch.object(main, "_uploads_dir", lambda: folder), \
                    patch.object(main.settings.uploads, "max_bytes", 100):
                with self.assertRaises(HTTPException) as caught:
                    await main.audio_upload(upload, False)
                self.assertEqual(caught.exception.status_code, 413)
                self.assertEqual(upload._chunks, [b"x"])  # no se leyó nada

        with tempfile.TemporaryDirectory(prefix="musicia-upload-") as name:
            asyncio.run(run(Path(name)))


class AudioServingTest(unittest.TestCase):
    def test_only_audio_files_are_served(self):
        async def run(folder):
            (folder / "pista.ficha.json").write_text("{}", encoding="utf-8")
            (folder / "pista.mp3").write_bytes(b"audio")
            with patch.object(main.settings.paths, "outputs_dir", folder):
                with self.assertRaises(HTTPException) as caught:
                    await main.music_audio("pista.ficha.json")
                self.assertEqual(caught.exception.status_code, 404)
                with self.assertRaises(HTTPException):
                    await main.music_audio("no-existe.mp3")
                response = await main.music_audio("pista.mp3")
                self.assertEqual(Path(response.path).name, "pista.mp3")

        with tempfile.TemporaryDirectory(prefix="musicia-serve-") as name:
            asyncio.run(run(Path(name)))


class RemixDspRateTest(unittest.TestCase):
    def test_output_uses_configured_sample_rate_and_public_pydub_api(self):
        with tempfile.TemporaryDirectory(prefix="musicia-dsp-") as name:
            folder = Path(name)
            source = folder / "tema.wav"
            AudioSegment.silent(duration=500, frame_rate=44100).export(source, format="wav")
            output = folder / "salida.mp3"
            request = main.RemixRequest(file_name="tema.wav", tempo=1.5, pitch_semitones=2)
            seconds = main._render_remix_dsp(source, output, request)
            self.assertGreater(seconds, 0)
            self.assertEqual(AudioSegment.from_file(output).frame_rate, main.settings.remix.sample_rate)


class DspLockTest(unittest.TestCase):
    def test_locks_do_not_accumulate(self):
        self.assertIsInstance(main._dsp_write_locks, WeakValueDictionary)

        async def run():
            first = await main._dsp_write_lock("solo-test")
            second = await main._dsp_write_lock("solo-test")
            self.assertIs(first, second)
            return first

        first = asyncio.run(run())
        del first
        gc.collect()
        self.assertNotIn("solo-test", main._dsp_write_locks)


if __name__ == "__main__":
    unittest.main()
