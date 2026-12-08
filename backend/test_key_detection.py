"""Detección de tonalidad (spec/02 [R5], decisión 2026-12-06).

Protege lo importante: la estimación devuelve la tónica/modo correctos en
señales tonales conocidas, declara su confianza y falla con el motivo real
cuando no hay material tonal suficiente. No se prueba «adivinar» música
real: para eso está la evidencia en memory.md.

    backend\\venv\\Scripts\\python.exe -m unittest backend.test_key_detection -v
"""

import math
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from audio_analysis import detect_key, key_pitch_class, key_relation  # noqa: E402

RATE = 22050


def _write_chord(path: Path, freqs: list[float], seconds: float = 8.0) -> None:
    """WAV mono 16-bit con las notas dadas, generado con la stdlib."""
    n = int(RATE * seconds)
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(RATE)
        frames = bytearray()
        for index in range(n):
            value = sum(math.sin(2 * math.pi * freq * index / RATE) for freq in freqs)
            value = value / len(freqs) if freqs else 0.0
            frames += struct.pack("<h", int(18000 * value))
        stream.writeframes(bytes(frames))


class DetectKeyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="musicia-key-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_triada_de_la_menor_da_la_menor(self):
        path = self.dir / "la-menor.wav"
        _write_chord(path, [220.00, 261.63, 329.63])  # A3, C4, E4
        result = detect_key(path)
        self.assertEqual(result["key"], "A minor")
        self.assertEqual(result["tonic"], "A")
        self.assertEqual(result["mode"], "minor")
        self.assertTrue(result["confident"])
        self.assertGreater(result["correlation"], 0.7)
        self.assertEqual(result["method"], "chroma_krumhansl")
        self.assertGreater(result["frames"], 0)

    def test_triada_de_mi_menor_da_la_menor(self):
        path = self.dir / "mi-menor.wav"
        _write_chord(path, [164.81, 196.00, 246.94])  # E3, G3, B3
        result = detect_key(path)
        self.assertEqual(result["key"], "E minor")
        self.assertTrue(result["confident"])

    def test_triada_de_do_mayor_estimada_sin_mentir_de_confianza(self):
        # Do mayor comparte las tres notas con La menor: la estimación es Do
        # mayor, pero el margen es corto y la confianza lo declara.
        path = self.dir / "do-mayor.wav"
        _write_chord(path, [261.63, 329.63, 392.00])  # C4, E4, G4
        result = detect_key(path)
        self.assertEqual(result["key"], "C major")
        strict = detect_key(path, min_margin=0.05)
        self.assertTrue(strict["confident"])
        self.assertFalse(result["confident"])

    def test_silencio_no_inventa_tonalidad(self):
        path = self.dir / "silencio.wav"
        _write_chord(path, [0.0], seconds=4.0)
        with self.assertRaises(ValueError) as ctx:
            detect_key(path)
        self.assertIn("tramas tonales", str(ctx.exception))

    def test_audio_corto_lanza_motivo_real(self):
        path = self.dir / "corto.wav"
        _write_chord(path, [220.0, 261.63, 329.63], seconds=2.0)
        with self.assertRaises(ValueError) as ctx:
            detect_key(path)
        self.assertIn("demasiado corto", str(ctx.exception))

    def test_archivo_inexistente_lanza(self):
        with self.assertRaises(FileNotFoundError):
            detect_key(self.dir / "no-existe.mp3")


class KeyRelationTest(unittest.TestCase):
    """Comparar tonalidades y decidir cuánto mover la voz (sin DSP)."""

    @staticmethod
    def _key(tonic, mode):
        return {"tonic": tonic, "mode": mode, "confident": True}

    def test_clase_de_altura_acepta_sostenidos_y_bemoles(self):
        self.assertEqual(key_pitch_class("A#"), key_pitch_class("Bb"))
        self.assertEqual(key_pitch_class("C"), 0)
        self.assertIsNone(key_pitch_class("H"))

    def test_misma_tonalidad_es_compatible_y_no_mueve(self):
        result = key_relation(self._key("A", "minor"), self._key("A", "minor"))
        self.assertTrue(result["compatible"])
        self.assertEqual(result["semitones"], 0)

    def test_relativa_mayor_menor_es_compatible(self):
        result = key_relation(self._key("A", "minor"), self._key("C", "major"))
        self.assertTrue(result["compatible"])
        self.assertEqual(result["relation"], "relative")
        self.assertEqual(result["semitones"], 0)

    def test_tonalidad_distinta_devuelve_el_camino_corto(self):
        result = key_relation(self._key("A#", "minor"), self._key("G#", "minor"))
        self.assertFalse(result["compatible"])
        self.assertEqual(result["semitones"], -2)

    def test_falta_de_datos_no_inventa_relacion(self):
        result = key_relation(None, self._key("A", "minor"))
        self.assertIsNone(result["compatible"])
        self.assertIsNone(result["semitones"])


if __name__ == "__main__":
    unittest.main()
