"""Verificación de audio y cuadre sin GPU (spec/02 [M3], spec/03 T6).

Lo que protege:
- `MusicService.verify_audio`: el guardián que decide si un MP3 del motor
  es real (existe, no vacío, duración > umbral) o un fallo.
- `plan_alignment` / `first_beat_seconds` / `bars_duration_seconds`: la
  lógica de cuadrar voz sobre base — mejor no cuadrar que destrozar.

Se ejecuta con el venv del backend, sin motor ni ventana:
    backend\\venv\\Scripts\\python.exe -m unittest backend.test_verify_align -v
"""

import asyncio
import math
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from mixer_service import (  # noqa: E402
    MAX_TEMPO_RATIO,
    MIN_TEMPO_RATIO,
    bars_duration_seconds,
    first_beat_seconds,
    octave_relation,
    plan_alignment,
)
from music_service import MusicEngineError, MusicService  # noqa: E402


def _write_sine_wav(path: Path, seconds: float, freq: float = 440.0, rate: int = 8000) -> None:
    """WAV mono 16-bit generado con la stdlib (sin ffmpeg para escribirlo)."""
    n = int(rate * seconds)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = b"".join(
            struct.pack("<h", int(20000 * math.sin(2 * math.pi * freq * i / rate)))
            for i in range(n)
        )
        w.writeframes(frames)


class VerifyAudioTest(unittest.TestCase):
    """verify_audio: existe + duración > umbral, o el error real."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="musicia-verify-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_archivo_inexistente_lanza_error_real(self):
        with self.assertRaises(MusicEngineError) as ctx:
            asyncio.run(MusicService.verify_audio(self.dir / "no-existe.mp3"))
        self.assertIn("no dejó el archivo", str(ctx.exception))

    def test_archivo_vacio_lanza_error_real(self):
        empty = self.dir / "vacio.mp3"
        empty.write_bytes(b"")
        with self.assertRaises(MusicEngineError) as ctx:
            asyncio.run(MusicService.verify_audio(empty))
        self.assertIn("vacío o corrupto", str(ctx.exception))

    def test_wav_valido_devuelve_su_duracion(self):
        real = self.dir / "ok.wav"
        _write_sine_wav(real, 0.5)
        duration = asyncio.run(MusicService.verify_audio(real))
        self.assertAlmostEqual(duration, 500.0, delta=10.0)

    def test_wav_bajo_el_umbral_lanza_error(self):
        short = self.dir / "corto.wav"
        _write_sine_wav(short, 0.5)
        with self.assertRaises(MusicEngineError):
            asyncio.run(MusicService.verify_audio(short, min_duration_ms=1000.0))


class PlanAlignmentTest(unittest.TestCase):
    """plan_alignment: cuadrar solo si el groove es fiable y el ajuste pequeño."""

    @staticmethod
    def _groove(bpm, conf=0.9, phase_ms=0.0, period_ms=None):
        return {
            "bpm": bpm,
            "confidence": conf,
            "phase_ms": phase_ms,
            "period_ms": period_ms or (60_000.0 / bpm),
        }

    def test_pista_en_tono_propone_cuadrar(self):
        plan = plan_alignment(self._groove(120), self._groove(120, phase_ms=100.0))
        self.assertIsNotNone(plan)
        self.assertAlmostEqual(plan["tempo_ratio"], 1.0)
        # La voz llega 100 ms tarde: hay que retrasarla 100 ms (fase negativa).
        self.assertAlmostEqual(plan["delay_ms"], -100.0, delta=0.1)

    def test_confianza_baja_no_cuadra(self):
        plan = plan_alignment(self._groove(120, conf=0.05), self._groove(120))
        self.assertIsNone(plan)

    def test_ajuste_demasiado_grande_no_cuadra(self):
        plan = plan_alignment(self._groove(180), self._groove(60))
        self.assertIsNone(plan)

    def test_ratio_en_los_limites_acepta(self):
        # 120 vs 100 → 1.2 (dentro de 0,8–1,25)
        plan = plan_alignment(self._groove(120), self._groove(100))
        self.assertIsNotNone(plan)
        self.assertTrue(MIN_TEMPO_RATIO <= plan["tempo_ratio"] <= MAX_TEMPO_RATIO)

    def test_ratio_fuera_de_los_limites_rechaza(self):
        self.assertIsNone(plan_alignment(self._groove(120), self._groove(90)))  # 1.33
        self.assertIsNone(plan_alignment(self._groove(90), self._groove(120)))  # 0.75

    def test_octava_de_la_voz_se_reconoce_sin_estirar(self):
        # Caso real 2026-12-08: base 160,00 y voz separada 79,47 (la mitad).
        self.assertEqual(octave_relation(160.0, 79.47), "half")
        self.assertEqual(octave_relation(79.47, 160.0), "double")
        self.assertIsNone(octave_relation(160.0, 150.0))
        self.assertIsNone(octave_relation(120.0, 90.0))  # 1,33: no es octava

    def test_tolerancia_de_octava_no_admite_cualquier_doble(self):
        self.assertEqual(octave_relation(160.0, 80.0, 0.03), "half")
        self.assertIsNone(octave_relation(160.0, 86.0, 0.03))  # 1,86 no es ×2
        with self.assertRaises(ValueError):
            octave_relation(0, 80.0)

    def test_desfase_se_normaliza_al_intervalo_de_un_golpe(self):
        # Desfase de 0,8 periodos = más corto restando un periodo (−0,2).
        plan = plan_alignment(self._groove(120), self._groove(120, phase_ms=400.0))
        self.assertIsNotNone(plan)
        period = 500.0
        self.assertLessEqual(abs(plan["delay_ms"]), period / 2)


class TimingHelpersTest(unittest.TestCase):
    """first_beat_seconds y bars_duration_seconds: números con carga musical."""

    def test_fase_negativa_es_un_golpe_anterior(self):
        # −100 ms con periodo 500 ms → el golpe válido cae en 400 ms.
        self.assertAlmostEqual(
            first_beat_seconds({"phase_ms": -100.0, "period_ms": 500.0}), 0.4
        )

    def test_fase_positiva_se_queda(self):
        self.assertAlmostEqual(
            first_beat_seconds({"phase_ms": 150.0, "period_ms": 500.0}), 0.15
        )

    def test_cuatro_compases_de_cuatro_no_son_cuatro_golpes(self):
        # 4 compases 4/4 a 120 bpm = 16 golpes = 8 s.
        self.assertAlmostEqual(bars_duration_seconds(120, 4, 4), 8.0)

    def test_bpm_invalido_lanza(self):
        with self.assertRaises(ValueError):
            bars_duration_seconds(0, 4, 4)

    def test_loop_sin_compases_lanza(self):
        with self.assertRaises(ValueError):
            bars_duration_seconds(120, 0, 4)


class VocalBaseMeasuredAlignmentTest(unittest.TestCase):
    """[R5] La voz se cuadra con el groove MEDIDO de la base, no con el pedido."""

    def setUp(self):
        import main  # tarde: el import de main cuesta

        self.main = main

    @staticmethod
    def _groove(bpm, conf=0.7, phase_ms=0.0):
        return {"bpm": bpm, "confidence": conf, "phase_ms": phase_ms,
                "period_ms": 60_000.0 / bpm, "duration_seconds": 180.0}

    @staticmethod
    def _key(tonic, mode="minor", confident=True):
        return {"key": f"{tonic} {mode}", "tonic": tonic, "mode": mode,
                "confident": confident, "correlation": 0.7, "margin": 0.2, "frames": 80}

    def _run(self, base, vocal, source_groove=None, source_key=None, base_key=None,
             beat=None):
        messages: list[str] = []
        captured: dict = {}
        self.main._key_cache.clear()

        def fake_beat(path, **_kwargs):
            if beat is None:
                raise ValueError("sin rejilla de golpes")
            if isinstance(beat, Exception):
                raise beat
            return dict(beat)

        def fake_detect(path):
            if Path(path).name.startswith("base"):
                if isinstance(base, Exception):
                    raise base
                return dict(base)
            if isinstance(vocal, Exception):
                raise vocal
            return dict(vocal)

        def fake_key(path, **_kwargs):
            if str(path).startswith("base") and base_key is not None:
                return dict(base_key)
            return None

        def fake_pitch(source, out, semitones, sample_rate):
            captured["pitch"] = {"source": str(source), "out": str(out),
                                 "semitones": semitones, "rate": sample_rate}
            return {"file_name": Path(out).name, "semitones": semitones}

        def fake_mix(_base, vocal_path, _out, **kwargs):
            captured["alignment"] = kwargs.get("alignment")
            captured["vocal"] = str(vocal_path)
            return {"applied": bool(kwargs.get("alignment")), "filters": ""}

        async def run():
            with patch.object(self.main, "detect_groove", side_effect=fake_detect), \
                    patch.object(self.main, "detect_beat", side_effect=fake_beat, create=True), \
                    patch.object(self.main, "detect_key", side_effect=fake_key), \
                    patch.object(self.main, "pitch_shift", side_effect=fake_pitch), \
                    patch.object(self.main, "plan_vocal_arrangement", return_value=None), \
                    patch.object(self.main.MixerService, "mix_tracks", side_effect=fake_mix):
                return await self.main._mezclar_voz_en_base(
                    Path("base.mp3"), Path("voz.mp3"), source_groove or {},
                    "mezcla", messages.append, source_key,
                )

        mixed, info = asyncio.run(run())
        return captured.get("alignment"), info, messages, captured

    def test_usa_el_bpm_y_la_fase_medidos_de_la_base(self):
        alignment, info, messages, _captured = self._run(
            self._groove(170.09, phase_ms=90.0), self._groove(167.6, phase_ms=10.0)
        )
        self.assertIsNotNone(alignment)
        self.assertEqual(alignment["base_bpm"], 170.09)
        self.assertAlmostEqual(alignment["tempo_ratio"], 170.09 / 167.6, places=4)
        self.assertAlmostEqual(alignment["delay_ms"], 80.0, delta=0.1)
        self.assertEqual(info["base_groove"]["bpm"], 170.09)
        self.assertIn("Base medida de verdad", " ".join(messages))

    def test_rejilla_de_golpes_cuadra_la_voz_si_el_groove_no(self):
        """La meseta de una base generada no impide el cuadre si hay rejilla."""
        alignment, info, messages, _captured = self._run(
            ValueError("El groove es incierto: el período elegido no destaca"),
            self._groove(167.6, phase_ms=10.0),
            beat=self._groove(168.0, conf=0.4, phase_ms=60.0),
        )
        self.assertIsNotNone(alignment)
        self.assertAlmostEqual(alignment["tempo_ratio"], 168.0 / 167.6, places=4)
        self.assertAlmostEqual(alignment["delay_ms"], 50.0, delta=0.1)
        self.assertEqual(info["base_groove_origin"], "beat_tracker")
        text = " ".join(messages)
        self.assertIn("rejilla de golpes", text)
        self.assertNotIn("Sin cuadre", text)

    def test_base_sin_groove_ni_rejilla_no_se_cuadra(self):
        alignment, info, messages, _captured = self._run(
            ValueError("El groove es incierto: meseta"), self._groove(167.6))
        self.assertIsNone(alignment)
        self.assertIsNone(info["base_groove_origin"])
        text = " ".join(messages)
        self.assertIn("Sin cuadre", text)
        self.assertIn("rejilla de golpes", text)

    def test_base_sin_pulso_no_se_cuadra_con_el_bpm_pedido(self):
        alignment, _info, messages, _captured = self._run(
            ValueError("El groove es incierto: sin pulso"), self._groove(167.6)
        )
        self.assertIsNone(alignment)
        text = " ".join(messages)
        self.assertIn("Sin cuadre", text)
        self.assertIn("no se pudo medir", text)

    def test_voz_sin_pulso_usa_la_mezcla_original_como_respaldo(self):
        alignment, info, messages, _captured = self._run(
            self._groove(170.0), ValueError("voz sin batería"),
            source_groove=self._groove(167.6, conf=0.5),
        )
        self.assertIsNotNone(alignment)
        self.assertEqual(info["vocal_groove_origin"], "mezcla original (respaldo)")
        self.assertIn("respaldo", " ".join(messages))

    def test_voz_medida_en_la_mitad_del_pulso_no_se_estira(self):
        """Base 160 y voz 79,47: misma rejilla en otra octava, no ×2,01 real."""
        alignment, info, messages, captured = self._run(
            self._groove(160.0, phase_ms=20.0), self._groove(79.47, conf=0.4, phase_ms=90.0)
        )
        self.assertIsNone(alignment)
        self.assertIsNone(captured["alignment"])
        self.assertTrue(info["tempo_match"])
        self.assertEqual(info["tempo_octave"], "half")
        text = " ".join(messages)
        self.assertIn("por octava", text)
        self.assertNotIn("Sin cuadre", text)

    def test_voz_medida_al_doble_del_pulso_no_se_estira(self):
        _alignment, info, _messages, captured = self._run(
            self._groove(79.47), self._groove(160.0, conf=0.4)
        )
        self.assertIsNone(captured["alignment"])
        self.assertEqual(info["tempo_octave"], "double")
        self.assertTrue(info["tempo_match"])

    def test_ratio_fuera_de_rango_no_estira(self):
        alignment, _info, messages, _captured = self._run(
            self._groove(90.0), self._groove(167.6)
        )
        self.assertIsNone(alignment)
        self.assertIn("fuera de", " ".join(messages))

    def test_transpone_la_voz_al_tono_de_la_base_si_es_pequeno(self):
        alignment, info, messages, captured = self._run(
            self._groove(170.09), self._groove(170.09),
            source_groove=self._groove(170.09, conf=0.5),
            source_key=self._key("A#"), base_key=self._key("G#"),
        )
        self.assertEqual(captured["pitch"]["semitones"], -2)
        self.assertEqual(info["transpose_semitones"], -2)
        self.assertFalse(info["key_match"])
        self.assertTrue(info["harmonically_aligned"])
        self.assertIn("tono-2", captured["vocal"])
        self.assertIn("Transpongo la voz -2", " ".join(messages))

    def test_no_transpone_si_el_ajuste_excede_el_limite_y_marca(self):
        alignment, info, messages, captured = self._run(
            self._groove(170.09), self._groove(170.09),
            source_groove=self._groove(170.09, conf=0.5),
            source_key=self._key("A#"), base_key=self._key("E", mode="major"),
        )
        self.assertNotIn("pitch", captured)
        self.assertEqual(info["transpose_semitones"], 0)
        self.assertFalse(info["key_match"])
        self.assertFalse(info["harmonically_aligned"])
        self.assertIn("fuera del límite", " ".join(messages))

    def test_relativas_no_transponen(self):
        alignment, info, _messages, captured = self._run(
            self._groove(170.09), self._groove(170.09),
            source_groove=self._groove(170.09, conf=0.5),
            source_key=self._key("A"), base_key=self._key("C", mode="major"),
        )
        self.assertNotIn("pitch", captured)
        self.assertTrue(info["key_match"])
        self.assertTrue(info["harmonically_aligned"])

    def test_marca_tempo_distinto_sin_descartar(self):
        alignment, info, _messages, _captured = self._run(
            self._groove(167.0), self._groove(170.09),
            source_groove=self._groove(170.09, conf=0.5),
        )
        self.assertIsNotNone(alignment)
        self.assertFalse(info["tempo_match"])
        self.assertIsNotNone(info["base_groove"])


class FichaMedidaTest(unittest.TestCase):
    """[M3] La ficha guarda el tempo medido; sin medición, no existe el campo."""

    def setUp(self):
        import main  # tarde: el import de main cuesta (carga config)

        self.main = main
        self.tmp = tempfile.TemporaryDirectory(prefix="musicia-ficha-m3-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_write_ficha_con_medicion_lleva_los_campos(self):
        out = self.dir / "pista.mp3"
        out.write_bytes(b"X")
        self.main._write_ficha(
            out, {"prompt": "techno", "bpm": 180},
            {"bpm_measured": 170.0, "bpm_confidence": 0.82},
        )
        ficha = self.main._read_ficha(out)
        self.assertEqual(ficha["bpm"], 180)          # lo pedido
        self.assertEqual(ficha["bpm_measured"], 170.0)  # lo medido
        self.assertEqual(ficha["bpm_confidence"], 0.82)

    def test_write_ficha_guarda_la_octava_que_cumple(self):
        out = self.dir / "octava.mp3"
        out.write_bytes(b"X")
        self.main._write_ficha(
            out, {"prompt": "techno", "bpm": 170},
            {"bpm_measured": 84.99, "bpm_confidence": 0.7},
        )
        ficha = self.main._read_ficha(out)
        self.assertEqual(ficha["bpm_normalized"], 169.98)
        self.assertEqual(ficha["octave"], "double")

    def test_write_ficha_no_marca_octava_si_ya_cumple_o_no_cumple(self):
        exact = self.dir / "exacta.mp3"
        exact.write_bytes(b"X")
        self.main._write_ficha(exact, {"bpm": 170},
                               {"bpm_measured": 170.0, "bpm_confidence": 0.9})
        self.assertNotIn("octave", self.main._read_ficha(exact))
        wrong = self.dir / "fuera.mp3"
        wrong.write_bytes(b"X")
        self.main._write_ficha(wrong, {"bpm": 199},
                               {"bpm_measured": 113.0, "bpm_confidence": 0.9})
        ficha = self.main._read_ficha(wrong)
        self.assertNotIn("bpm_normalized", ficha)
        self.assertNotIn("octave", ficha)

    def test_write_ficha_sin_medicion_no_inventa_campos(self):
        out = self.dir / "sin-medir.mp3"
        out.write_bytes(b"X")
        self.main._write_ficha(out, {"bpm": 180}, None)
        ficha = self.main._read_ficha(out)
        self.assertNotIn("bpm_measured", ficha)
        self.assertNotIn("bpm_confidence", ficha)

    def test_carry_ficha_no_arrastra_el_tempo_medido_del_origen(self):
        origin = self.dir / "origen.mp3"
        origin.write_bytes(b"X")
        target = self.dir / "remix.mp3"
        target.write_bytes(b"X")
        self.main._write_ficha(
            origin, {"bpm": 180}, {"bpm_measured": 170.0, "bpm_confidence": 0.9}
        )
        self.main._carry_ficha(origin, target, "remix")
        ficha = self.main._read_ficha(target)
        self.assertNotIn("bpm_measured", ficha)  # el del origen no le vale
        self.assertEqual(ficha["task_type"], "remix")

    def test_carry_ficha_acepta_medicion_fresca(self):
        origin = self.dir / "origen.mp3"
        origin.write_bytes(b"X")
        target = self.dir / "nuevo.mp3"
        target.write_bytes(b"X")
        self.main._write_ficha(
            origin, {"bpm": 180}, {"bpm_measured": 170.0, "bpm_confidence": 0.9}
        )
        self.main._carry_ficha(
            origin, target, "remix",
            bpm_measured=168.0, bpm_confidence=0.7,
        )
        ficha = self.main._read_ficha(target)
        self.assertEqual(ficha["bpm_measured"], 168.0)

    def test_measure_bpm_de_un_silencio_no_devuelve_nada(self):
        # 9 s de silencio: pasa la longitud mínima del detector, pero no hay
        # periodicidad → el detector lanza y _measure_bpm devuelve None.
        silence = self.dir / "silencio.wav"
        _write_sine_wav(silence, 9.0, freq=0.0)
        self.assertIsNone(self.main._measure_bpm(silence))

    def test_measure_bpm_de_audio_inexistente_no_lanza(self):
        # El fallo de medición no puede tumbar nada: devuelve None y ya.
        self.assertIsNone(self.main._measure_bpm(self.dir / "no-existe.mp3"))

    def test_original_measurement_preserves_groove_precision_for_tempo_duration(self):
        from audio_analysis import detect_groove
        from config import AppSettings
        from remix_project import RemixProjectRequest, timeline_plan
        path = self.dir / "fractional-pulse.wav"
        rate, bpm, seconds = 8000, 166.25, 20
        period = 60 / bpm
        with wave.open(str(path), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(rate)
            stream.writeframes(b"".join(struct.pack("<h", int(
                (20000 if (index / rate) % period < 0.08 else 500)
                * math.sin(2 * math.pi * 220 * index / rate)))
                for index in range(rate * seconds)))
        groove = detect_groove(path)
        measured = self.main._measure_bpm(path)
        self.assertEqual(measured["bpm_measured"], groove["bpm"])
        self.assertNotEqual(measured["bpm_measured"], round(groove["bpm"], 1))
        settings = AppSettings()
        groups = {group["id"]: "keep" for group in settings.remix.groups}
        automatic = RemixProjectRequest(source_name=path.name, scope="groups", groups=groups, bpm=199)
        manual = automatic.model_copy(update={"source_bpm": groove["bpm"]})
        self.assertEqual(timeline_plan(automatic, seconds, settings, measured)["natural_duration_seconds"],
                         timeline_plan(manual, seconds, settings)["natural_duration_seconds"])



class VocalBaseTempoAttemptTest(unittest.TestCase):
    """Modo voz (spec/02 [R5], 2026-12-08): la base se mide contra el BPM pedido."""

    def setUp(self):
        import main  # tarde: el import de main cuesta (carga config)

        self.main = main

    def test_a_base_inside_the_tolerance_obeys(self):
        measured = {"bpm": 169.5, "confidence": 0.8}
        self.assertTrue(self.main._tempo_obeys(measured, 168, 2.0))
        self.assertTrue(self.main._tempo_obeys({"bpm": 166.0}, 168, 2.0))

    def test_a_base_outside_the_tolerance_does_not_obey(self):
        self.assertFalse(self.main._tempo_obeys({"bpm": 159.0}, 168, 2.0))
        self.assertFalse(self.main._tempo_obeys({"bpm": 90.0}, 168, 2.0))

    def test_a_half_time_measurement_obeys_its_octave(self):
        # Caso real del A/B 2026-12-08: base a 85 medida con objetivo 170.
        self.assertTrue(self.main._tempo_obeys({"bpm": 84.99}, 170, 2.0))
        self.assertTrue(self.main._tempo_obeys({"bpm": 339.98}, 170, 2.0))

    def test_a_non_octave_relation_still_does_not_obey(self):
        self.assertFalse(self.main._tempo_obeys({"bpm": 42.5}, 170, 2.0))
        self.assertFalse(self.main._tempo_obeys({"bpm": 113.0}, 170, 2.0))

    def test_the_octave_still_obeys_the_absolute_tolerance(self):
        self.assertFalse(self.main._tempo_obeys({"bpm": 83.0}, 170, 2.0))
        self.assertTrue(self.main._tempo_obeys({"bpm": 85.5}, 170, 2.0))

    def test_an_unmeasurable_base_does_not_accredit_the_requested_tempo(self):
        self.assertFalse(self.main._tempo_obeys(None, 168, 2.0))
        self.assertFalse(self.main._tempo_obeys({}, 168, 2.0))
        self.assertFalse(self.main._tempo_obeys({"bpm": None}, 168, 2.0))

    def test_without_a_requested_tempo_there_is_nothing_to_verify(self):
        self.assertIsNone(self.main._tempo_obeys({"bpm": 120.0}, None, 2.0))
        self.assertIsNone(self.main._tempo_obeys(None, None, 2.0))

    def test_a_negative_tolerance_is_rejected(self):
        with self.assertRaises(MusicEngineError):
            self.main._tempo_obeys({"bpm": 120.0}, 120, -1.0)

    def test_attempts_come_from_configuration_and_are_at_least_one(self):
        self.assertEqual(self.main._vocal_base_tempo_attempts(3), 3)
        for bad in (0, -1, True, 2.5, "3", None):
            with self.subTest(bad=bad), self.assertRaises(MusicEngineError):
                self.main._vocal_base_tempo_attempts(bad)


class TempoAttemptSelectionTest(unittest.TestCase):
    """Modo voz: reintentar cuando la base no obedece y publicar la última."""

    def setUp(self):
        import main

        self.main = main

    def _take(self, *obeys):
        return [(Path(f"base-{index}.mp3"), None, None, value)
                for index, value in enumerate(obeys)]

    def test_a_compliant_base_is_published_without_retrying(self):
        take, state, again = self.main._select_tempo_attempt(
            self._take(True, True), 1, 3, 168)
        self.assertEqual(state, "compliant")
        self.assertFalse(again)
        self.assertEqual(len(take), 2)

    def test_a_partial_batch_keeps_only_the_measurements_that_obey(self):
        take, state, again = self.main._select_tempo_attempt(
            self._take(False, True), 1, 3, 168)
        self.assertEqual(state, "compliant_partial")
        self.assertFalse(again)
        self.assertEqual([item[3] for item in take], [True])

    def test_a_disobedient_base_asks_for_another_sample_while_attempts_remain(self):
        original = self._take(False)
        take, state, again = self.main._select_tempo_attempt(original, 1, 3, 168)
        self.assertIsNone(state)
        self.assertTrue(again)
        self.assertIs(take, original)

    def test_exhausted_attempts_publish_the_last_base_marked(self):
        original = self._take(False)
        take, state, again = self.main._select_tempo_attempt(original, 3, 3, 168)
        self.assertEqual(state, "last_marked")
        self.assertFalse(again)
        self.assertIs(take, original)

    def test_without_a_requested_tempo_there_is_no_retry(self):
        take, state, again = self.main._select_tempo_attempt(
            self._take(False), 1, 3, None)
        self.assertEqual(state, "not_requested")
        self.assertFalse(again)
        self.assertEqual(len(take), 1)

    def test_an_attempt_outside_the_configured_range_is_rejected(self):
        for attempt, attempts in ((0, 3), (4, 3), (True, 3), (1, 0)):
            with self.subTest(attempt=attempt, attempts=attempts), \
                    self.assertRaises(MusicEngineError):
                self.main._select_tempo_attempt(self._take(False), attempt, attempts, 168)


if __name__ == "__main__":
    unittest.main()
