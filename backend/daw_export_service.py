"""Exporta una pista como paquete para DAW (stems WAV + MIDI transcrito).

No genera proyectos propietarios (.flp/.als). Entrega un ZIP con:
- stems WAV (Demucs, 4 pistas)
- MIDI transcrito por stem melódico (Basic Pitch, aproximado)
- metadata.json (BPM/tonalidad/duración/fuente)

Todo corre en local. Basic Pitch vive en un venv propio (backend/basicpitch-venv)
para no meter TensorFlow en backend/venv.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Callable

from loguru import logger

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _python(settings) -> Path:
    return Path(settings.daw_export.venv_python).expanduser()


def is_available(settings) -> tuple[bool, str]:
    py = _python(settings)
    if not py.is_file():
        return False, f"No está instalado Basic Pitch ({py})."
    try:
        proc = subprocess.run(
            [str(py), "-c", "import basic_pitch; print('ok')"],
            capture_output=True, text=True, errors="replace", timeout=60,
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"No se pudo comprobar Basic Pitch: {exc}"
    if proc.returncode == 0 and "ok" in (proc.stdout or ""):
        return True, "Exportación DAW disponible."
    tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-2:]
    return False, "Basic Pitch no responde: " + (" | ".join(tail) or "error desconocido")


def _run(cmd: list[str], timeout: int, cancelled: Callable[[], bool] | None, env: dict | None = None) -> subprocess.CompletedProcess:
    started = time.monotonic()
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, errors="replace", env=env) as proc:
        try:
            while True:
                if cancelled and cancelled():
                    raise RuntimeError("Cancelado por el usuario")
                if time.monotonic() - started > timeout:
                    raise RuntimeError("La exportación DAW agotó el tiempo máximo configurado")
                try:
                    out, err = proc.communicate(timeout=2)
                    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if proc.poll() is None:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                                   capture_output=True, text=True, errors="replace", timeout=15)
                else:
                    proc.terminate()
                try:
                    proc.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate()


def _basic_pitch_cmd(py: Path) -> list[str]:
    exe = py.parent / ("basic-pitch.exe" if os.name == "nt" else "basic-pitch")
    if exe.is_file():
        return [str(exe)]
    # fallback: módulo (no siempre expone __main__)
    return [str(py), "-m", "basic_pitch"]


def _transcribe_stem(py: Path, wav: Path, midi_dir: Path, stem_id: str, timeout: int,
                     cancelled: Callable[[], bool] | None) -> Path | None:
    if not wav.is_file() or wav.stat().st_size == 0:
        return None
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = _basic_pitch_cmd(py) + [str(midi_dir), str(wav), "--save-midi"]
    proc = _run(cmd, timeout, cancelled, env=env)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-4:]
        raise RuntimeError(f"MIDI de {stem_id} falló: {' | '.join(tail) or 'error desconocido'}")
    # basic-pitch nombra <basename>_basic_pitch.mid
    produced = midi_dir / f"{wav.stem}_basic_pitch.mid"
    if not produced.is_file():
        # fallback: último mid generado
        mids = sorted(midi_dir.glob("*.mid"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not mids:
            raise RuntimeError(f"Basic Pitch no produjo MIDI para {stem_id}")
        produced = mids[0]
    target = midi_dir / f"{stem_id}.mid"
    if produced != target:
        if target.exists():
            target.unlink()
        produced.replace(target)
    return target


def export_daw(source: Path, out_dir: Path, stem_name: str, settings,
               ficha: dict | None = None,
               cancelled: Callable[[], bool] | None = None,
               progress: Callable[[str], None] | None = None) -> dict:
    from separator_service import SeparatorService

    py = _python(settings)
    ok, msg = is_available(settings)
    if not ok:
        raise RuntimeError(msg)
    if not source.is_file():
        raise FileNotFoundError(f"No existe el audio: {source.name}")

    out_dir.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="musicia-daw-", dir=str(out_dir)))
    try:
        if progress:
            progress("Separando pistas (Demucs)…")
        sep = SeparatorService.separate_groups(source, work, "stems", settings.remix, cancelled)
        groups = sep.get("groups", [])
        stems_dir = work / "stems"
        midi_dir = work / "midi"
        stems_dir.mkdir(parents=True, exist_ok=True)
        midi_dir.mkdir(parents=True, exist_ok=True)

        stem_files = []
        for g in groups:
            gid = g.get("id")
            src = work / g.get("file_name", "")
            if not src.is_file():
                continue
            dst = stems_dir / f"{gid}.wav"
            shutil.copy2(src, dst)
            stem_files.append({"id": gid, "file": f"stems/{dst.name}"})

        midi_files = []
        wanted = {str(x) for x in (settings.daw_export.midi_stems or [])}
        for g in groups:
            gid = str(g.get("id"))
            if gid not in wanted:
                continue
            wav = stems_dir / f"{gid}.wav"
            if not wav.is_file():
                continue
            if progress:
                progress(f"Transcribiendo MIDI: {gid}…")
            midi = _transcribe_stem(py, wav, midi_dir, gid,
                                    settings.daw_export.transcribe_timeout_seconds, cancelled)
            if midi and midi.is_file():
                midi_files.append({"id": gid, "file": f"midi/{midi.name}", "approximate": True})

        meta = {
            "source": source.name,
            "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "duration_seconds": ficha.get("duration_seconds") if isinstance(ficha, dict) else None,
            "bpm": (ficha or {}).get("bpm") if isinstance(ficha, dict) else None,
            "bpm_measured": (ficha or {}).get("bpm_measured") if isinstance(ficha, dict) else None,
            "key": (ficha or {}).get("key_scale") if isinstance(ficha, dict) else None,
            "separation_model": settings.daw_export.demucs_model,
            "midi_transcriber": "basic-pitch (aproximado, audio->notas)",
            "stems": stem_files,
            "midi": midi_files,
            "notes": [
                "MIDI transcrito desde audio: aproximado, no notas originales del modelo.",
                "La batería se entrega como WAV (drums.wav); la conversión a MIDI de batería es menos fiel.",
                "No se genera proyecto propietario (.flp/.als). Importa los WAV/MIDI en tu DAW.",
            ],
        }
        (work / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        base_name = stem_name[:-4] if stem_name.lower().endswith("-daw") else stem_name
        zip_name = f"{base_name}-daw.zip"
        zip_path = out_dir / zip_name
        # asegurar único
        base = zip_path.stem
        n = 2
        while zip_path.exists():
            zip_path = out_dir / f"{base}-{n}.zip"
            n += 1
        if progress:
            progress("Empaquetando ZIP…")
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for p in sorted(stems_dir.glob("*.wav")):
                z.write(p, f"stems/{p.name}")
            for p in sorted(midi_dir.glob("*.mid")):
                z.write(p, f"midi/{p.name}")
            z.write(work / "metadata.json", "metadata.json")

        logger.info(f"Exportación DAW lista: {zip_path.name} ({zip_path.stat().st_size} bytes)")
        return {
            "zip_name": zip_path.name,
            "stems": [s["id"] for s in stem_files],
            "midi": [m["id"] for m in midi_files],
            "size_bytes": zip_path.stat().st_size,
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)
