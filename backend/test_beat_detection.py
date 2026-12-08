"""Rejilla de golpes (detect_beat): pulso real medido sobre ataques.

Lo que protege:
- Un tren de golpes a un BPM conocido se mide con ese BPM, no con su mitad.
- La fase medida cae donde cae el golpe.
- Sin ataques periódicos no se inventa una rejilla: se lanza el motivo real.
- La configuración inválida se rechaza en vez de medir con valores basura.

Se ejecuta con el venv del backend, sin motor ni GPU:
    backend\\venv\\Scripts\\python.exe -m unittest backend.test_beat_detection -v
"""

import math
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from audio_analysis import detect_beat  # noqa: E402
from config import AppSettings  # noqa: E402

RATE = 22050


def _write_pulse_wav(path: Path, *, bpm: float, seconds: float = 24.0,
                     phase: float = 0.1, rate: int = RATE) -> None:
    """Bombo (60 Hz con caída) + clic (1,8 kHz) cada tiempo del BPM pedido."""
    count = int(rate * seconds)
    samples = np.zeros(count, dtype=np.float64)
    period = 60.0 / bpm
    moment = phase
    length = int(0.12 * rate)
    tt = np.arange(length) / rate
    envelope = np.exp(-tt * 35.0)
    pulse = 0.7 * np.sin(2 * math.pi * 60.0 * tt) * envelope \
        + 0.25 * np.sin(2 * math.pi * 1800.0 * tt) * np.exp(-tt * 180.0)
    while moment < seconds - 0.2:
        start = int(moment * rate)
        piece = pulse[:min(length, count - start)]
        samples[start:start + len(piece)] += piece
        moment += period
    pcm = np.clip(samples * 32767.0, -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(rate)
        stream.writeframes(pcm.tobytes())


class DetectBeatTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="musicia-beat-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_medida_conocida_no_se_queda_en_la_mitad(self):
        for bpm in (120.0, 170.0):
            path = self.dir / f"pulso-{bpm:.0f}.wav"
            _write_pulse_wav(path, bpm=bpm)
            with self.subTest(bpm=bpm):
                result = detect_beat(path)
                self.assertAlmostEqual(result["bpm"], bpm, delta=2.0)
                self.assertEqual(result["method"], "beat_tracker")
                self.assertGreaterEqual(result["confidence"], 0.12)

    def test_la_fase_cae_donde_cae_el_golpe(self):
        path = self.dir / "pulso-fase.wav"
        _write_pulse_wav(path, bpm=120.0, phase=0.1)
        result = detect_beat(path)
        period = 60_000.0 / result["bpm"]
        # La fase se declara dentro de ±medio período.
        distance = abs(((result["phase_ms"] - 100.0 + period / 2) % period) - period / 2)
        self.assertLessEqual(distance, 40.0)

    def test_sin_ataques_periodicos_no_inventa_rejilla(self):
        path = self.dir / "ruido.wav"
        samples = np.random.default_rng(3).normal(0.0, 0.25, RATE * 12)
        pcm = np.clip(samples * 32767.0, -32768, 32767).astype("<i2")
        with wave.open(str(path), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(RATE)
            stream.writeframes(pcm.tobytes())
        with self.assertRaisesRegex(ValueError, "rejilla de golpes es incierta"):
            detect_beat(path)

    def test_audio_corto_lanza_el_motivo(self):
        path = self.dir / "corto.wav"
        _write_pulse_wav(path, bpm=120.0, seconds=3.0)
        with self.assertRaisesRegex(ValueError, "demasiado corto"):
            detect_beat(path)

    def test_configuracion_invalida_se_rechaza(self):
        path = self.dir / "pulso.wav"
        _write_pulse_wav(path, bpm=120.0)
        settings = AppSettings().remix
        settings.beat_harmonics = 0
        with self.assertRaisesRegex(ValueError, "Configuración de rejilla"):
            detect_beat(path, settings=settings)
        settings = AppSettings().remix
        settings.beat_shoulder_ratio = 1.0
        with self.assertRaisesRegex(ValueError, "Configuración de rejilla"):
            detect_beat(path, settings=settings)


if __name__ == "__main__":
    unittest.main()
