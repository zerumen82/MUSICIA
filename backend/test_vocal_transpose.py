"""Transposición real de la voz sin cambiar su tempo (spec/02 [R5], 2026-12-06).

Se ejecuta con ffmpeg real y una señal conocida: el tono debe moverse los
semitonos pedidos y la duración debe quedarse igual. No prueba calidad
artística; prueba que el DSP no estira la pista ni miente con el tono.

    backend\\venv\\Scripts\\python.exe -m unittest backend.test_vocal_transpose -v
"""

import math
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from mixer_service import pitch_shift  # noqa: E402

RATE = 48000


def _write_sine(path: Path, freq: float, seconds: float = 3.0) -> None:
    n = int(RATE * seconds)
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(RATE)
        stream.writeframes(b"".join(
            struct.pack("<h", int(12000 * math.sin(2 * math.pi * freq * i / RATE)))
            for i in range(n)
        ))


def _dominant_frequency(path: Path) -> float:
    with wave.open(str(path), "rb") as stream:
        rate = stream.getframerate()
        frames = stream.readframes(stream.getnframes())
    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float64)
    spectrum = np.abs(np.fft.rfft(samples * np.hanning(samples.size)))
    freqs = np.fft.rfftfreq(samples.size, 1.0 / rate)
    return float(freqs[int(np.argmax(spectrum))])


class PitchShiftTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="musicia-tono-")
        self.dir = Path(self.tmp.name)
        self.source = self.dir / "la.wav"
        _write_sine(self.source, 220.0, seconds=3.0)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sube_dos_semitonos_y_conserva_la_duracion(self):
        out = self.dir / "sube.wav"
        info = pitch_shift(self.source, out, 2, RATE)
        self.assertEqual(info["semitones"], 2)
        self.assertTrue(out.exists())
        self.assertAlmostEqual(_dominant_frequency(out), 246.94, delta=2.0)
        with wave.open(str(out), "rb") as stream:
            seconds = stream.getnframes() / stream.getframerate()
        self.assertAlmostEqual(seconds, 3.0, delta=0.08)

    def test_baja_dos_semitonos(self):
        out = self.dir / "baja.wav"
        pitch_shift(self.source, out, -2, RATE)
        self.assertAlmostEqual(_dominant_frequency(out), 196.00, delta=2.0)

    def test_desplazamiento_cero_es_error(self):
        with self.assertRaises(ValueError):
            pitch_shift(self.source, self.dir / "cero.wav", 0, RATE)

    def test_desplazamiento_mayor_de_una_octava_es_error(self):
        with self.assertRaises(ValueError):
            pitch_shift(self.source, self.dir / "octava.wav", 13, RATE)


if __name__ == "__main__":
    unittest.main()
