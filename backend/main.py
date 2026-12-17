"""API de Musicia: creación, mezcla y remix de música con IA en local.

Endpoints
---------
GET  /api/info              información del servicio
GET  /health                estado real del motor local ACE-Step
POST /music/generate        crea una generación real en el motor local
GET  /music/status/{job_id} estado y resultado de una generación
GET  /music/audio/{name}    descarga el audio generado
POST /audio/remix/ai        remix con IA (voz original + base nueva)
... (el resto, en orden de aparición más abajo)

Nada aquí es simulado: cada endpoint hace el trabajo real y devuelve error si falla.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import mimetypes
import os
import re
import subprocess
import tempfile
import time
import uuid
from contextlib import asynccontextmanager
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Literal
from weakref import WeakValueDictionary

from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger
from pydantic import BaseModel, Field
from pydub.exceptions import CouldntDecodeError

from config import BACKEND_DIR, PROJECT_ROOT, get_settings
from engine_lifecycle import EngineLifecycle, EngineLifecycleMiddleware
from process_logs import collect_process_logs
from audio_analysis import analyze_audio, detect_beat, detect_groove, detect_key, key_relation
from audio_service import (
    MAX_GAIN_DB as PROC_MAX_GAIN_DB,
    MAX_FADE_MS as PROC_MAX_FADE_MS,
    MAX_PITCH_SEMITONES as PROC_MAX_PITCH,
    MAX_TEMPO as PROC_MAX_TEMPO,
    MIN_GAIN_DB as PROC_MIN_GAIN_DB,
    MIN_TEMPO as PROC_MIN_TEMPO,
    process_audio,
)
from mixer_service import (
    MAX_TEMPO_RATIO, MIN_GROOVE_CONFIDENCE, MIN_TEMPO_RATIO, TARGET_LUFS, MixerService,
    bars_duration_seconds, crossfade, first_beat_seconds, force_tempo, make_loop,
    measure_loudness, nearest_octave_bpm, normalize_track, octave_relation, pitch_shift,
    plan_alignment,
    plan_vocal_arrangement,
)
from separator_service import SeparatorService
from separator_service import free_vram_mb
from separator_service import is_available as separator_available
from separator_service import pick_device
from prompt_enhancer import (
    REMIX_BASES,
    REMIX_BASS_BALANCED,
    REMIX_BASS_STRONG,
    REMIX_DYN_EXPRESSIVE,
    REMIX_DYN_STEADY,
    REMIX_PAUSES,
    enhance_prompt,
)
from prompt_style import analyze_prompt, known_exclusion_spans, style_caption
from prompt_style import MIN_LENGTH as PROMPT_MIN_LENGTH
from style_translator import style_for_engine, translate_style_details, translation_warnings
from genre_glossary import (
    VOCAB_PATH,
    combine as glossary_combine,
    entry_count as glossary_entry_count,
    search as glossary_search,
)
from music_service import (
    GenerationRequest,
    MusicEngineError,
    MusicService,
    engine_is_converting,
    lyrics_are_song,
)
from remix_project import (
    RemixProjectRuntime,
    remix_cover_strength_for,
    replacement_request_seed,
)
from remix_sequence import step_caption
from source_understanding import active_analysis, register_source_understanding

settings = get_settings()

# Las rutas DSP de escritura (mezcla, tempo, crossfade, remix, proceso) hacen
# ffmpeg/pydub sincrono: se ejecutan fuera del bucle de la API con
# asyncio.to_thread para que el sondeo HTTP concurrente siga respondiendo.
# El candado por stem de salida serializa solo las peticiones que comparten el
# nombre: salidas y fichas distintas, sin pisar material existente y sin dejar
# reservas definitivas tras errores (no se crea fichero hasta el DSP real).
# WeakValueDictionary: el candado vive mientras alguien lo usa; sin fugas.
_dsp_write_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
_dsp_write_locks_guard = asyncio.Lock()


async def _dsp_write_lock(stem: str) -> asyncio.Lock:
    async with _dsp_write_locks_guard:
        lock = _dsp_write_locks.get(stem)
        if lock is None:
            lock = asyncio.Lock()
            _dsp_write_locks[stem] = lock
        return lock
music = MusicService(settings)


async def _engine_control(action: str) -> str:
    """Use the supervisor's PID-verified lifecycle controls."""
    script = PROJECT_ROOT / "scripts" / "ensure_local.ps1"
    timeout = settings.acestep.lifecycle_stop_timeout_seconds
    if action == "WakeEngine":
        timeout = settings.acestep.lifecycle_start_timeout_seconds
    command = [
        "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", str(script), f"-{action}",
    ]
    if action in {"WakeEngine", "IdleEngine"}:
        command += [
            "-StartTimeoutSeconds" if action == "WakeEngine" else "-StopTimeoutSeconds",
            str(max(1, int(timeout))),
        ]
    deadline = time.monotonic() + timeout

    def _run_control(remaining: float) -> tuple[int | None, str | None, tuple[str, str]]:
        """Ejecuta el script; la salida va a ficheros temporales, NUNCA a tuberías.

        Los hijos de larga vida que ensure_local arranca (el motor) heredan
        los extremos de escritura de una tubería anónima: el lector de
        subprocess nunca recibiría su EOF y communicate() esperaría para
        siempre aunque el script ya hubiera salido bien (incidente
        2026-10-20: el despertar quedó colgado reteniendo la lease R18
        mientras el motor siguió vivo). Un fichero temporal no se hereda
        como tubería: la salida se lee al terminar el script.
        """
        with tempfile.TemporaryFile() as salida, tempfile.TemporaryFile() as error:
            codigo: int | None = None
            fallo: str | None = None
            try:
                attempt_command = list(command)
                if action in {"WakeEngine", "IdleEngine"}:
                    attempt_command[-1] = str(max(1, int(min(timeout, remaining))))
                codigo = subprocess.run(
                    attempt_command, stdout=salida, stderr=error,
                    timeout=remaining,
                ).returncode
            except (OSError, subprocess.TimeoutExpired) as exc:
                fallo = f"ensure_local {action} failed: {exc}"
            salida.seek(0)
            error.seek(0)
            texto_salida = salida.read().decode(errors="replace").strip()
            texto_error = error.read().decode(errors="replace").strip()
            return codigo, fallo, (texto_salida, texto_error)

    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError(f"ensure_local {action} exceeded its configured timeout ({timeout:g}s)")
        codigo, fallo, (texto_salida, texto_error) = await asyncio.to_thread(_run_control, remaining)
        if fallo:
            detail = (texto_error or texto_salida or "").strip()
            raise RuntimeError(f"{fallo}: {detail}" if detail else fallo)
        if (action in {"WakeEngine", "IdleEngine"} and codigo == 1
                and texto_salida == "BUSY" and not texto_error):
            # Otro supervisor ya está arrancando/parando; conserva la lease
            # y el plazo global mientras ese control real termina.
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError(f"ensure_local {action} exceeded its configured timeout ({timeout:g}s): BUSY")
            await asyncio.sleep(min(settings.acestep.poll_interval, remaining))
            continue
        if codigo:
            detail = (texto_error or texto_salida or "").strip()
            raise RuntimeError(f"ensure_local {action} exited {codigo}: {detail}")
        return texto_salida


async def _reconcile_engine_lifecycle() -> None:
    """Adopt process state only after the supervisor verifies its ownership."""
    response = await _engine_control("InspectEngine")
    try:
        status = json.loads(response)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"ensure_local InspectEngine returned invalid JSON: {response}") from exc
    if not isinstance(status, dict):
        raise RuntimeError("ensure_local InspectEngine returned an invalid status")
    engine_lifecycle.reconcile(
        str(status.get("state") or ""),
        str(status["error"]) if status.get("error") else None,
    )


async def _wake_engine() -> str:
    """Despierta (o relanza) el motor verificado antes de una operación real."""
    return await _engine_control("WakeEngine")


async def _idle_engine() -> str:
    """Reposo del motor al terminar la última operación admitida (R18)."""
    return await _engine_control("IdleEngine")


engine_lifecycle = EngineLifecycle(
    enabled=True,
    wake=_wake_engine,
    pause=_idle_engine,
)
music.engine_lifecycle = engine_lifecycle

# Seguimiento de generaciones en curso. El motor es quien decide el estado real;
# aquí solo guardamos la salida descargada y los datos de la tarea.
jobs: dict[str, dict[str, Any]] = {}
# La traducción puede tardar en cargar. El bucle sigue atendiendo /health,
# y dos envíos no reservan a la vez.
_ADMIT_GENERATION = asyncio.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # En Windows, los cortes abruptos de conexión (Electron/navegador) dejan
    # trazas benignas de ConnectionResetError en el proactor. Se silencian.
    loop = asyncio.get_event_loop()
    default_handler = loop.get_exception_handler()
    def _quiet_handler(loop, context):
        exc = context.get("exception")
        if isinstance(exc, ConnectionResetError):
            return
        if default_handler is not None:
            default_handler(loop, context)
        else:
            loop.default_exception_handler(context)
    loop.set_exception_handler(_quiet_handler)
    _load_history()
    await music.start()
    engine_lifecycle.activate()
    app.state.engine_lifecycle = engine_lifecycle
    try:
        await _reconcile_engine_lifecycle()
    except Exception as exc:
        # Si el motor ya responde, no se queda bloqueado en "error":
        # se adopta "idle" para que la generación pueda despertarlo.
        try:
            if (await music.health()).get("reachable"):
                engine_lifecycle.reconcile("idle")
                logger.warning("Motor alcanzable pero reconciliación falló; se adopta idle: %s", exc)
            else:
                engine_lifecycle.report_error(f"Startup engine reconciliation failed: {exc}")
                logger.error(engine_lifecycle.error)
        except Exception as exc2:  # noqa: BLE001
            engine_lifecycle.report_error(f"Startup engine reconciliation failed: {exc2}")
            logger.error(engine_lifecycle.error)
    logger.info("Musicia API lista | motor ACE-Step: " + settings.acestep.base_url)
    try:
        yield
    finally:
        engine_lifecycle.deactivate()
        await music.aclose()


app = FastAPI(title="Musicia API", lifespan=lifespan)
ENGINE_OPERATION_PATHS = (
    "/audio/remix/ai",
    "/music/generate",
    "/music/remix/analyze",
    "/music/remix/project",
    "/music/write_lyrics",
)
app.add_middleware(
    EngineLifecycleMiddleware,
    lifecycle=engine_lifecycle,
    paths=ENGINE_OPERATION_PATHS,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    # Sin cookies ni autenticación no hay nada que credencializar; con
    # credenciales, un origen ampliado en config abriría demasiado.
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)


# ---------------------------------------------------------------------------
# Esquemas
# ---------------------------------------------------------------------------


class MixRequest(BaseModel):
    base_track: str
    vocal_track: str
    output_name: str | None = None
    base_volume: float = 0
    vocal_volume: float = 0
    align: bool = Field(default=False, description="Cuadrar tempo y fase de la voz con la base")
    normalize_lufs: bool = Field(default=True, description="Normalizar a -14 LUFS con pico -1 dBTP")
    base_kind: str | None = Field(default=None, description="upload | output: de qué lista viene la base")
    vocal_kind: str | None = Field(default=None, description="upload | output: de qué lista viene la voz")


class MixPlanRequest(BaseModel):
    """Pide la propuesta de alineación ANTES de mezclar (transparencia)."""

    base_track: str
    vocal_track: str
    base_kind: str | None = Field(default=None, description="upload | output: de qué lista viene la base")
    vocal_kind: str | None = Field(default=None, description="upload | output: de qué lista viene la voz")


class SeparateRequest(BaseModel):
    """Extrae la voz de una pista (voces + base) para poder remezclar."""

    file_name: str
    output_name: str | None = None
    source_kind: str | None = Field(default=None, description="upload | output: de qué lista viene")


class TempoRequest(BaseModel):
    """Fuerza el tempo de una pista (para bootlegs: medio/doble tiempo)."""

    file_name: str
    bpm: float | None = Field(default=None, description="Tempo objetivo en BPM")
    mode: str = Field(default="half", description="half | double | bpm")
    output_name: str | None = None
    source_kind: str | None = Field(default=None, description="upload | output: de qué lista viene")


class LoopRequest(BaseModel):
    """Exporta un loop. Sin segundos, corta los compases configurados desde el golpe."""

    file_name: str
    seconds: float | None = Field(default=None, gt=1, le=120)
    start_seconds: float = Field(default=0, ge=0)
    output_name: str | None = None
    source_kind: str | None = Field(default=None, description="upload | output: de qué lista viene")


class CrossfadeRequest(BaseModel):
    """Funde varias pistas igualando su tempo (estilo DJ)."""

    tracks: list[str]
    fade_seconds: float = 4.0
    output_name: str | None = None
    track_kinds: list[str | None] | None = Field(
        default=None, description="upload | output por pista, en el mismo orden que tracks"
    )


class AiRemixRequest(BaseModel):
    """Reestilo con IA (cover nativo): el motor oye la pista y la reviste.

    Fuerza manual manda; vacía = configuración. Duración vacía = la
    del tema. La ausencia de letra no ordena eliminar la voz original.
    """

    file_name: str
    prompt: str = Field(min_length=PROMPT_MIN_LENGTH, description="Estilo nuevo del reestilo")
    bpm: float | None = None
    seed: int | None = Field(default=None, ge=0)
    output_name: str | None = None
    duration_seconds: float | None = Field(default=None, description="Duración elegida; vacía = la del tema")
    lyrics: str | None = Field(default=None, description="Letra nueva opcional; vacía no ordena eliminar la voz")
    instrumental: bool | None = None
    source_kind: str | None = Field(default=None, description="upload | output: de qué lista viene")
    cover_strength: float | None = Field(
        default=None, ge=0, le=1, description="Fuerza manual del cover (0-1); vacío = configuración"
    )
    guidance_scale: float | None = Field(
        default=None, ge=0, allow_inf_nan=False, description="Guidance manual; vacío = el del modelo"
    )
    pattern: dict[str, list[bool]] | None = Field(
        default=None, description="Patrón de batería opcional; inyecta ritmo en la base instrumental"
    )
    mode: Literal["reestilar", "voz"] = Field(
        default="reestilar",
        description="reestilar = el motor oye tu pista y la reviste (la voz cambia); voz = tu voz se conserva y la música es nueva",
    )
    base_mode: Literal["prompt", "cover"] | None = Field(
        default=None,
        description=("En modo voz: prompt = base text2music solo desde el texto; "
                     "cover = reestiliza el instrumental separado. Vacío = configuración"),
    )


class MusicGenRequest(BaseModel):
    prompt: str = Field(min_length=PROMPT_MIN_LENGTH, description="Descripción del estilo musical")
    lyrics: str | None = Field(default=None, description="Letra; obligatoria si no es instrumental")
    instrumental: bool | None = None
    output_name: str | None = Field(default=None, description="Nombre de la canción que elige el usuario")
    duration_seconds: float | None = None
    bpm: int | None = None
    key_scale: str | None = None
    time_signature: str | None = None
    language: str | None = None
    inference_steps: int | None = Field(default=None, gt=0)
    guidance_scale: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    seed: int | None = None
    batch_size: int | None = Field(default=None, gt=0)
    audio_format: str | None = None
    model: str | None = None
    task_type: str | None = Field(default=None, description="text2music, cover o repaint")
    source_name: str | None = Field(default=None, description="Audio de origen para cover y repaint")
    source_kind: str | None = Field(default=None, description="upload | output: de qué lista viene el origen")
    repaint_start: float | None = None
    repaint_end: float | None = None
    cover_strength: float | None = None
    use_format: bool | None = Field(
        default=None, description="El LM formatea caption y letra; vacío = lo que diga la config"
    )


class AudioProcessRequest(BaseModel):
    """Post-proceso de un audio existente en outputs/ (por nombre, nunca rutas)."""

    file_name: str
    output_name: str | None = None
    gain_db: float = 0.0
    fade_in_ms: int = 0
    fade_out_ms: int = 0
    trim_start_s: float = 0.0
    trim_end_s: float | None = None


class RemixRequest(BaseModel):
    """Remix real de un audio subido o generado: efectos DSP con pydub."""

    file_name: str
    output_name: str | None = None
    source_kind: str | None = Field(default=None, description="upload | output: de qué lista viene")
    tempo: float = 1.0          # 0.5 = mitad de velocidad, 2.0 = doble
    pitch_semitones: float = 0.0
    reverse: bool = False
    gain_db: float = 0.0
    fade_in_ms: int = 0
    fade_out_ms: int = 0
    trim_start_s: float = 0.0
    trim_end_s: float | None = None


class EnhancePromptRequest(BaseModel):
    """Mejora de prompt por reglas locales de producción."""

    prompt: str
    bpm: int | None = None
    main_style: str | None = None
    influence_styles: list[str] = Field(default_factory=list)
    include_descriptions: bool = True
    exclusion_source: str | None = None


class RemixPromptRequest(BaseModel):
    """Petición de prompt sugerido para remixar/re-crear un audio subido."""

    file_name: str
    kind: str = "musica"   # musica | voz | mixta | otro
    source_kind: str | None = Field(default=None, description="upload | output: de qué lista viene")


class RenameRequest(BaseModel):
    """Nuevo nombre de una pista existente (biblioteca o subidas)."""

    new_name: str = Field(min_length=1, description="Nombre que elige el usuario, con o sin extensión")
    source_kind: str | None = Field(default=None, description="upload | output: de qué lista viene")


class DeleteManyRequest(BaseModel):
    """Borrado en bloque de la biblioteca (spec/02 [L2]): una petición, reporte por archivo."""

    names: list[str] = Field(min_length=1, max_length=100, description="Nombres de MP3 en outputs/, 1 a 100")


class WriteLyricsRequest(BaseModel):
    """Petición de letra automática al LM local del motor (spec A3)."""

    prompt: str = Field(min_length=1, description="Descripción del tema y del estilo")
    lyrics: str = Field(default="", description="Letra previa del usuario: se estructura y mejora")
    language: str | None = None
    duration_seconds: float | None = None
    bpm: int | None = None
    key_scale: str | None = None


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _safe_name(raw: str | None, fallback: str, suffix: str = "") -> str:
    """Nombre de fichero seguro (sin rutas ni caracteres problemáticos).

    Conserva espacios, acentos y paréntesis para que el nombre que escribe
    el usuario sea el nombre real de su canción; solo elimina lo que Windows
    prohíbe en ficheros y lo que rompería una URL.
    """
    stem = re.sub(r"[\\/]+", " - ", raw or "")   # separadores → guion, nunca recortan texto
    stem = Path(stem).name
    stem = re.sub(r"[\\:*?\"<>|]+", " ", stem)   # prohibidos en Windows
    stem = re.sub(r"[^\w .()\-]", "", stem, flags=re.UNICODE)
    stem = re.sub(r"\s+", " ", stem).strip(" .-")
    stem = stem[: settings.generation.max_slug_chars].strip(" .-") or fallback
    if suffix and not stem.lower().endswith(suffix):
        stem = f"{stem}{suffix}"
    return stem


def _resolve_output(output_name: str) -> Path:
    """Resuelve un nombre dentro del directorio de salidas, bloqueando escapes."""
    candidate = (settings.outputs_dir / Path(output_name).name).resolve()
    if settings.outputs_dir not in candidate.parents:
        raise HTTPException(status_code=400, detail="Nombre de fichero no válido")
    return candidate


# Prefijo de las pistas que el usuario no ha nombrado (decisión del usuario, spec E1).
DEFAULT_STEM = "pista-sin-nombre"


def _versioned_stem(base: str, index: int) -> str:
    """Reserva el ordinal dentro del límite configurado del nombre."""
    ordinal = f" ({index})"
    room = settings.generation.max_slug_chars - len(ordinal)
    if room < 1:
        raise HTTPException(status_code=400, detail="El límite de longitud configurado no permite numerar versiones")
    return f"{base[:room].rstrip(' .-')}{ordinal}"


def _unique_output_path(stem: str, suffix: str) -> Path:
    """Ruta libre para `stem` en outputs/, numerando: nombre, (2), (3)…

    Nunca pisa una pista existente: el usuario elige el nombre y la app
    desambigua sola (spec/02 Épica E).
    """
    candidate = _resolve_output(_safe_name(stem, DEFAULT_STEM, suffix=suffix))
    if not candidate.exists():
        return candidate
    base = candidate.name[:-len(suffix)] if suffix else candidate.name
    for index in range(2, settings.generation.max_name_versions + 1):
        # El ordinal es parte del nombre: reservar su espacio evita que
        # _safe_name lo recorte y vuelva a probar siempre el mismo fichero.
        candidate = _resolve_output(f"{_versioned_stem(base, index)}{suffix}")
        if not candidate.exists():
            return candidate
    raise HTTPException(status_code=409, detail="Demasiadas versiones con ese nombre")


def _find_audio(name: str, kind: str | None = None) -> Path:
    """Localiza un audio en outputs/ o en uploads/.

    La UI dice de qué lista viene (`source_kind`): esa carpeta manda y la
    otra solo es reserva. Sin kind se mantiene el orden viejo (outputs
    primero) para no romper a MEZCLA, que ya desambigua a favor de bib.
    """
    if kind is None:
        resolvers = (_resolve_output, _resolve_upload)
    elif kind == "upload":
        resolvers = (_resolve_upload, _resolve_output)
    elif kind == "output":
        resolvers = (_resolve_output, _resolve_upload)
    else:
        raise HTTPException(status_code=400, detail="source_kind tiene que ser upload u output")
    for resolver in resolvers:
        try:
            candidate = resolver(name)
        except HTTPException:
            continue
        if candidate.exists():
            return candidate
    raise HTTPException(status_code=404, detail="Audio no encontrado")


def _derive_stem(source_name: str, marker: str) -> str:
    """Stem heredado de una fuente + marca (remix, ajuste, ia…), sin acumular.

    'mi-cancion-remix.mp3' + 'remix' -> 'mi-cancion-remix' (no '-remix-remix').
    """
    stem = Path(source_name).stem
    stem = re.sub(r"^[0-9a-f]{8}-", "", stem, flags=re.IGNORECASE)  # prefijo de subida
    suffix = f"-{marker}"
    if stem.lower().endswith(suffix):
        stem = stem[: -len(suffix)]
    return f"{stem}{suffix}"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ficha_path(audio_path: Path) -> Path:
    return audio_path.with_suffix(".ficha.json")


def _tempo_octave_fields(asked_bpm, measured_bpm, tolerance_bpm):
    """Equivalencia de octava que se guarda en la ficha: (normalizado, factor).

    Devuelve (None, None) si no hay ambos BPM, si el medido ya coincide, o si
    su octava más cercana no cumple el pedido dentro de la tolerancia. No
    convierte relaciones arbitrarias.
    """
    if asked_bpm is None or measured_bpm is None:
        return None, None
    try:
        asked = float(asked_bpm)
        measured = float(measured_bpm)
        tolerance = float(tolerance_bpm)
        normalized = nearest_octave_bpm(measured, asked)
    except (TypeError, ValueError):
        return None, None
    if abs(normalized - asked) > tolerance or abs(normalized - measured) <= 1e-9:
        return None, None
    return round(normalized, 2), ("double" if normalized > measured else "half")


def _write_ficha(audio_path: Path, job: dict[str, Any], measured: dict[str, Any] | None = None) -> None:
    """Datos de la pista al lado del MP3. Sin esto, un remix posterior va a ciegas.

    `measured` ([M3]) es el tempo real medido en el MP3 recién terminado.
    Si es None (no se pudo medir), los campos no existen: nada inventado.
    """
    ficha = {
        "name": audio_path.name,
        "prompt": job.get("prompt"),
        "lyrics": job.get("lyrics"),
        "bpm": job.get("bpm"),
        "task_type": job.get("task_type") or "text2music",
        "source_name": job.get("source_name"),
        "seed": job.get("seed"),
        "seed_requested": job.get("seed_requested", job.get("seed")),
        "seed_origin": job.get("seed_origin", "unknown"),
        "effective_parameters": job.get("effective_parameters"),
        "provenance": job.get("provenance"),
        "key_scale": job.get("key_scale"),
        "time_signature": job.get("time_signature"),
        "model": job.get("model"),
        "duration_seconds": job.get("duration_seconds"),
        "created_at": job.get("created_at"),
    }
    if measured:
        ficha["bpm_measured"] = measured.get("bpm_measured")
        ficha["bpm_confidence"] = measured.get("bpm_confidence")
        normalized, octave = _tempo_octave_fields(
            job.get("bpm"), measured.get("bpm_measured"),
            settings.remix.tempo_verify_tolerance_bpm)
        if octave:
            ficha["bpm_normalized"] = normalized
            ficha["octave"] = octave
    if job.get("peak_gain_db") is not None:
        ficha["peak_gain_db"] = job.get("peak_gain_db")
    if job.get("target_true_peak_dbtp") is not None:
        ficha["target_true_peak_dbtp"] = job.get("target_true_peak_dbtp")
    loudness = job.get("loudness")
    if isinstance(loudness, dict) and loudness.get("input_tp") is not None:
        ficha["published_true_peak_dbtp"] = loudness.get("input_tp")
    _ficha_path(audio_path).write_text(
        json.dumps(ficha, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _drop_ficha(audio_path: Path) -> None:
    """Borra la ficha si existe. Un MP3 sin pareja no deja un JSON huérfano."""
    _ficha_path(audio_path).unlink(missing_ok=True)


def _move_ficha(source: Path, target: Path) -> None:
    """La ficha viaja con el audio al renombrar y actualiza el nombre de dentro."""
    src = _ficha_path(source)
    if not src.exists():
        return
    dest = _ficha_path(target)
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = None
    if isinstance(data, dict):
        data["name"] = target.name
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        if src != dest:
            src.unlink(missing_ok=True)
        return
    if src != dest:
        src.replace(dest)


def _carry_ficha(source: Path, target: Path, task_type: str, **overrides: Any) -> None:
    """Copia la ficha del origen al MP3 nuevo y marca qué operación lo creó."""
    data = _read_ficha(source) or {}
    data["name"] = target.name
    data["task_type"] = task_type
    data["source_name"] = source.name
    generation_keys = ("seed", "seed_requested", "seed_origin", "effective_parameters", "provenance")
    source_generation = {key: data[key] for key in generation_keys if key in data}
    if source_generation:
        data["source_generation"] = source_generation
    # La semilla/payload del origen no son los de un derivado DSP ni los de
    # otra generación. Un None explícito conserva la incertidumbre real.
    for key in generation_keys:
        data.pop(key, None)
    data.update(seed=None, seed_origin="not_applicable")
    # El BPM medido en el origen NO describe al fichero nuevo (un remix o un
    # ajuste pueden cambiarlo): se quita salvo que esta llamada traiga una
    # medición fresca ([M3], nada maquillado).
    if overrides.get("bpm_measured") is None:
        data.pop("bpm_measured", None)
        data.pop("bpm_confidence", None)
    for key, value in overrides.items():
        if value is not None or key in generation_keys:
            data[key] = value
    _ficha_path(target).write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _read_ficha(audio_path: Path) -> dict[str, Any] | None:
    path = _ficha_path(audio_path)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _measure_bpm(path: Path, target_bpm: float | None = None) -> dict[str, Any] | None:
    """BPM real del MP3 (spec/02 [M3]). None si no hay tempo claro.

    La medición es auxiliar en las rutas de generación habituales: si no se
    puede medir, se intenta con analyze_audio (menos preciso) y, si tampoco,
    se devuelve None sin inventar un BPM. Si hay target_bpm, normaliza por
    octava cuando la versión normalizada queda cerca del objetivo.
    """
    try:
        groove = detect_groove(path)
    except (ValueError, OSError, RuntimeError, CouldntDecodeError) as exc:
        # La medición es opcional por diseño, pero se registra el error real
        # con su traza: un fallo de disco o codec no debe parecer «sin BPM».
        logger.warning(f"Sin BPM medido por groove para {path.name}: {exc!r}", exc_info=True)
        try:
            analysis = analyze_audio(path)
            bpm = analysis.get("bpm")
            if bpm:
                result = {
                    "bpm_measured": round(float(bpm), 2),
                    "bpm_confidence": 0.0,
                    "beat_clock_bpm": round(float(bpm), 2),
                    "beat_clock_origin": "analysis_fallback",
                }
                if target_bpm and math.isfinite(float(target_bpm)):
                    normalized = nearest_octave_bpm(float(bpm), float(target_bpm))
                    if abs(normalized - float(bpm)) > 1e-9 and abs(normalized - float(target_bpm)) <= settings.remix.tempo_verify_tolerance_bpm:
                        result["bpm_normalized"] = round(normalized, 3)
                        result["octave"] = "double" if normalized < float(bpm) else "half"
                return result
        except (ValueError, OSError, RuntimeError, CouldntDecodeError) as fallback_exc:
            logger.warning(f"Sin BPM por análisis para {path.name}: {fallback_exc!r}")
        return None
    result = {
        "bpm_measured": round(float(groove["bpm"]), 2),
        "bpm_confidence": round(float(groove.get("confidence") or 0), 3),
    }
    if target_bpm and math.isfinite(float(target_bpm)):
        normalized = nearest_octave_bpm(float(result["bpm_measured"]), float(target_bpm))
        if abs(normalized - float(result["bpm_measured"])) > 1e-9 and abs(normalized - float(target_bpm)) <= settings.remix.tempo_verify_tolerance_bpm:
            result["bpm_normalized"] = round(normalized, 3)
            result["octave"] = "double" if normalized < float(result["bpm_measured"]) else "half"
    return result


# ---------------------------------------------------------------------------
# Background: descarga y verificación del audio generado
# ---------------------------------------------------------------------------


def _human_phase(engine_status: int, progress_text: str, stage: str = "") -> str:
    """Traduce el estado del motor a una fase que una persona entienda."""
    if engine_status == 1:
        return "Descargando y verificando el audio"
    stage_low = (stage or "").lower()
    if stage_low == "queued":
        return "En cola del motor (esperando turno en la GPU)"
    if "start" in stage_low or "infer" in stage_low or "diffus" in stage_low:
        return "Sintetizando el audio (difusión por pasos)"
    if engine_is_converting(stage, progress_text):
        return "Convirtiendo a audio final"
    text = (progress_text or "").lower()
    if "load" in text or "carg" in text:
        return "Cargando el modelo en la GPU (la primera vez tarda varios minutos)"
    if "infer" in text or "step" in text or "diffus" in text:
        return "Sintetizando el audio (difusión por pasos)"
    if "text" in text or "lm" in text or "lyric" in text:
        return "Preparando la estructura musical"
    return "Trabajando en el motor (esto tarda 1-3 min con la GPU)"


async def _finalize_generation(job_id: str) -> None:
    """Espera al motor, descarga el audio y comprueba que no está vacío.

    Mientras espera, enriquece el job con fase humana, tiempo transcurrido
    y un registro de eventos para que la UI nunca parezca colgada.
    """
    job = jobs[job_id]
    if job.get("cancelled"):
        logger.info(f"Generación {job_id[:8]} ya cancelada antes de arrancar: no se envía nada")
        job.update(compute_active=False, engine_active=False)
        _save_history()
        return
    job["compute_active"] = True
    started = time.monotonic()
    # Ficheros que crea ESTE trabajo. Si termina en fallo o cancelado se
    # retiran: nunca se publica un MP3 truncado ni se ocupa un nombre para
    # siempre (la reserva de nombre no crea fichero hasta la descarga real).
    created: list[Path] = []
    # No se vacían los eventos: el alta ya dejó los suyos (p. ej. el aviso
    # de «Caption compuesto»). log_event recorta a 30, no crece sin límite.

    def log_event(text: str) -> None:
        elapsed = round(time.monotonic() - started, 1)
        job["events"].append({"t": elapsed, "text": text})
        # Solo los últimos 30 eventos (no crece sin límite)
        del job["events"][:-30]
        logger.info(f"[{job_id[:8]}] +{elapsed}s {text}")

    # El trabajo pasa a CREANDO en cuanto el motor acepta la tarea:
    # si no, la UI lo mostraría en cola hasta el final.
    job["status"] = "running"
    log_event("Tarea aceptada; enviada al motor local")

    def on_update(status: Any) -> None:
        """Callback síncrono: actualiza progreso, fase y eventos."""
        _throw_if_cancelled(job)
        prev_text = job.get("engine_progress_text", "")
        job["engine_status"] = status.status
        job["engine_progress_text"] = status.progress_text or prev_text
        job["engine_progress"] = status.progress
        job["progress_ratio"] = status.moving_progress()
        job["stage"] = status.stage
        job["phase"] = _human_phase(status.status, status.progress_text, status.stage)
        job["elapsed_seconds"] = round(time.monotonic() - started, 1)
        if not status.succeeded and not status.failed:
            job["status"] = "running"
        if status.progress_text and status.progress_text != prev_text:
            log_event(status.progress_text)

    try:
        job["engine_active"] = True
        try:
            final = await music.wait(job["engine_task_id"], on_update=on_update)
        finally:
            job["engine_active"] = False
        _throw_if_cancelled(job)
        if not final.succeeded:
            raise MusicEngineError(final.error or "El motor terminó la tarea con error")

        log_event("Audio generado por el motor; descargando…")
        job["phase"] = "Descargando el audio desde el motor"

        tracks = [item for item in final.tracks if item.file]
        if not tracks:
            raise MusicEngineError("El motor no devolvió ningún archivo de audio")
        if len(tracks) > 1:
            log_event(f"El motor devolvió {len(tracks)} variantes (batch 2): se guardan todas.")

        saved: list[str] = []
        first_duration_ms = 0
        first_metas = None
        first_caption = None
        for index, track in enumerate(tracks):
            _throw_if_cancelled(job)
            if index == 0:
                output_path = _resolve_output(job["output_name"])
                if output_path.exists():
                    # Otro flujo (DSP, separación, remix) creó ese nombre
                    # mientras el motor generaba. Se numera; nunca se pisa.
                    output_path = _unique_output_path(output_path.stem, output_path.suffix or ".mp3")
                    job["output_name"] = output_path.name
            else:
                variant_stem = f"{Path(job['output_name']).stem}-v{index + 1}"
                output_path = _unique_output_path(_safe_name(variant_stem, DEFAULT_STEM), ".mp3")
            # Se anota ANTES de descargar: una descarga a medias también se limpia.
            if not output_path.exists():
                created.append(output_path)
            await music.download(track.file, output_path)
            _throw_if_cancelled(job)
            if index == 0:
                log_event("Audio descargado; verificando duración…")
                job["phase"] = "Verificando el audio generado"
            duration_ms = await music.verify_audio(output_path)
            _throw_if_cancelled(job)
            if job.get("task_type") in {"cover", "repaint"}:
                if index == 0:
                    log_event(f"Igualando el volumen al master ({TARGET_LUFS:g} LUFS)")
                    job["phase"] = f"Master a {TARGET_LUFS:g} LUFS"
                mastered = output_path.with_name(f"{output_path.stem}-master.mp3")
                try:
                    normalized = await asyncio.to_thread(
                        normalize_track, output_path, mastered,
                        settings.remix.peak_limit_dbfs,
                    )
                    job["loudness"] = normalized["loudness"]
                    job["peak_gain_db"] = normalized["peak_gain_db"]
                    job["target_true_peak_dbtp"] = normalized["target_true_peak_dbtp"]
                    _throw_if_cancelled(job)
                    mastered.replace(output_path)
                finally:
                    mastered.unlink(missing_ok=True)
                duration_ms = await music.verify_audio(output_path)
                _throw_if_cancelled(job)
            if index == 0:
                first_duration_ms, first_metas, first_caption = duration_ms, track.metas, track.prompt
            saved.append(output_path.name)
            # [M3] Tempo real del MP3 terminado, en su ficha. La medición es
            # opcional: si falla, la ficha se queda sin campos (no se inventa).
            measured = await asyncio.to_thread(_measure_bpm, output_path)
            _throw_if_cancelled(job)
            asked_bpm = job.get("bpm")
            if measured and asked_bpm:
                raw = measured.get("bpm_measured")
                if raw and math.isfinite(float(raw)) and math.isfinite(float(asked_bpm)):
                    normalized = nearest_octave_bpm(float(raw), float(asked_bpm))
                    if abs(normalized - float(asked_bpm)) <= settings.remix.tempo_verify_tolerance_bpm and abs(normalized - float(raw)) > 1e-9:
                        measured = {**measured, "bpm_normalized": round(normalized, 3),
                                    "octave": "double" if normalized < float(raw) else "half"}
                    else:
                        measured = {**measured, "bpm_normalized": round(normalized, 3)}
                    effective = float(measured.get("bpm_normalized") or raw)
                    if abs(effective - float(asked_bpm)) > settings.remix.tempo_verify_tolerance_bpm:
                        ratio = float(asked_bpm) / effective
                        if MIN_TEMPO_RATIO <= ratio <= MAX_TEMPO_RATIO:
                            adjusted = output_path.with_name(f"{output_path.stem}-tempo.wav")
                            try:
                                if index == 0:
                                    log_event(f"Ajustando BPM a {asked_bpm:g} (medido {effective:g})…")
                                    job["phase"] = "Ajustando el tempo al BPM pedido"
                                target_duration = (duration_ms / 1000) / ratio
                                await asyncio.to_thread(MixerService.tempo_audio, output_path, adjusted, ratio, target_duration, settings.remix)
                                # reexportar a mp3 en el mismo destino (sin normalizar loudness)
                                mastered = output_path.with_name(f"{output_path.stem}-tempo.mp3")
                                await asyncio.to_thread(lambda: subprocess.run(
                                    ['ffmpeg', '-y', '-v', 'error', '-i', str(adjusted), '-codec:a', 'libmp3lame', '-b:a', '192k', str(mastered)],
                                    check=True, capture_output=True))
                                mastered.replace(output_path)
                                adjusted.unlink(missing_ok=True)
                                duration_ms = await music.verify_audio(output_path)
                                _throw_if_cancelled(job)
                                remeasured = await asyncio.to_thread(_measure_bpm, output_path)
                                if remeasured:
                                    raw2 = remeasured.get("bpm_measured")
                                    if raw2 and math.isfinite(float(raw2)):
                                        norm2 = nearest_octave_bpm(float(raw2), float(asked_bpm))
                                        remeasured = {**remeasured, "bpm_normalized": round(norm2, 3),
                                                      "tempo_adjusted": True, "tempo_adjust_ratio": round(ratio, 6)}
                                    measured = remeasured
                                else:
                                    measured = {**measured, "tempo_adjusted": True, "tempo_adjust_ratio": round(ratio, 6)}
                            except Exception as tempo_exc:
                                for p in (adjusted, output_path.with_name(f"{output_path.stem}-tempo.mp3")):
                                    p.unlink(missing_ok=True)
                                logger.warning(f"No se pudo ajustar BPM de {output_path.name}: {tempo_exc}")
                                if index == 0:
                                    log_event(f"Aviso: no se pudo ajustar el tempo ({tempo_exc})")
                        elif index == 0:
                            log_event(f"Aviso: BPM medido {effective:g} lejos de {asked_bpm:g} (ratio fuera de rango); se conserva el audio")
            if index == 0:
                if measured:
                    shown = measured.get('bpm_normalized') or measured.get('bpm_measured')
                    conf = measured.get('bpm_confidence', 0) or 0
                    log_event(
                        f"Tempo medido: {shown:g} bpm "
                        f"(seguridad {conf * 100:.0f}%)"
                    )
                else:
                    log_event("Tempo: sin medición fiable (la ficha no lleva BPM medido)")
            _write_ficha(output_path, {**job, "seed_requested": job.get("seed"),
                                     "seed": track.seed, "seed_origin": track.seed_origin}, measured)

        _throw_if_cancelled(job)
        job.update(
            status="succeeded",
            phase="Lista",
            duration_seconds=round(first_duration_ms / 1000, 2),
            metas=first_metas,
            engine_caption=first_caption,
            variants=saved,
            variant_metadata=[{"file_name": name, "seed": track.seed, "seed_origin": track.seed_origin}
                              for name, track in zip(saved, tracks)],
            elapsed_seconds=round(time.monotonic() - started, 1),
            completed_at=_now(),
        )
        log_event(f"Completado: {', '.join(saved)} ({first_duration_ms / 1000:.1f} s)")
        logger.info(f"Generación {job_id} lista: {', '.join(saved)} ({first_duration_ms / 1000:.1f} s)")
    except Exception as exc:  # noqa: BLE001 - el error real se propaga al estado del job
        if job.get("cancelled"):
            job.update(status="failed", phase="Cancelado", error=CANCELLED_MESSAGE,
                       completed_at=_now())
            log_event("Cancelado por el usuario; no se publica un resultado completado")
        else:
            job.update(status="failed", error=str(exc), phase="Error", completed_at=_now())
            log_event(f"Fallo: {exc}")
            logger.error(f"Generación {job_id} falló: {exc}")
    finally:
        if job.get("status") != "succeeded":
            for path in created:
                path.unlink(missing_ok=True)
                _ficha_path(path).unlink(missing_ok=True)
        job.update(compute_active=False, engine_active=False)
        _save_history()


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/info")
async def root() -> dict[str, Any]:
    return {
        "service": "Musicia",
        "mode": "local",
        "engine": settings.acestep.base_url,
        "model": settings.generation.model,
    }


@app.get("/health")
async def health() -> dict[str, Any]:
    """Estado real del motor: si no responde, lo decimos claramente."""
    if engine_lifecycle.active and engine_lifecycle.state == "reconciling":
        try:
            await _reconcile_engine_lifecycle()
        except Exception as exc:
            engine_lifecycle.report_error(f"Engine state reconciliation failed: {exc}")
            logger.error(engine_lifecycle.error)
    idle = engine_lifecycle.active and engine_lifecycle.state == "idle"
    engine_status = (
        {"reachable": False, "idle": True}
        if idle else await music.health()
    )
    if (
        engine_lifecycle.active
        and engine_lifecycle.state == "starting"
        and engine_lifecycle.operation_count == 0
        and engine_status.get("reachable")
    ):
        engine_lifecycle.reconcile("awake")
    elif (
        engine_lifecycle.active
        and engine_lifecycle.state in {"awake", "starting"}
        and engine_lifecycle.operation_count == 0
        and not engine_status.get("reachable")
    ):
        try:
            await _reconcile_engine_lifecycle()
        except Exception as exc:
            engine_lifecycle.report_error(f"Engine state reconciliation failed: {exc}")
            logger.error(engine_lifecycle.error)
        if engine_lifecycle.state == "idle":
            engine_status = {"reachable": False, "idle": True}
    return {
        "api": "ok",
        "engine_url": settings.acestep.base_url,
        "engine": engine_status,
        "engine_lifecycle": {
            "state": engine_lifecycle.state,
            "error": engine_lifecycle.error,
            "active_operations": engine_lifecycle.operation_count,
        },
    }


@app.post("/audio/mix")
async def mix_audio(request: MixRequest) -> dict[str, Any]:
    """Mezcla base + voz reales en outputs/ fuera del bucle de la API."""
    for label, gain in (
        ("base_volume", request.base_volume),
        ("vocal_volume", request.vocal_volume),
    ):
        if not settings.mixer.min_gain_db <= gain <= settings.mixer.max_gain_db:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"{label} debe estar entre {settings.mixer.min_gain_db} y "
                    f"{settings.mixer.max_gain_db} dB"
                ),
            )
    stem = _safe_name(request.output_name, Path(settings.mixer.default_output_name).stem)
    async with await _dsp_write_lock(stem):
        output_path = _unique_output_path(stem, ".mp3")

        # Las pistas llegan por nombre; la UI dice de qué lista viene cada una.
        def _resolve_track(name: str, kind: str | None) -> str:
            return str(_find_audio(name, kind))

        base_path = _resolve_track(request.base_track, request.base_kind)
        vocal_path = _resolve_track(request.vocal_track, request.vocal_kind)
        try:
            arrangement = await asyncio.to_thread(
                plan_vocal_arrangement, Path(base_path), Path(vocal_path), settings.mixer
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        try:
            alignment = None
            if arrangement:
                info = await asyncio.to_thread(
                    MixerService.arrange_vocals,
                    base_path,
                    vocal_path,
                    str(output_path),
                    arrangement,
                    request.base_volume,
                    request.vocal_volume,
                    normalize_lufs=request.normalize_lufs,
                    fade_s=settings.mixer.vocal_slice_fade_s,
                    peak_limit_dbfs=settings.remix.peak_limit_dbfs,
                )
            else:
                if request.align:
                    alignment = await asyncio.to_thread(
                        _mix_alignment,
                        request.base_track,
                        request.vocal_track,
                        request.base_kind,
                        request.vocal_kind,
                    )
                info = await asyncio.to_thread(
                    MixerService.mix_tracks,
                    base_path,
                    vocal_path,
                    str(output_path),
                    request.base_volume,
                    request.vocal_volume,
                    alignment=alignment,
                    normalize_lufs=request.normalize_lufs,
                    peak_limit_dbfs=settings.remix.peak_limit_dbfs,
                )
        except HTTPException:
            raise
        except Exception as exc:
            logger.error(f"Mezcla falló: {exc}")
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        _carry_ficha(
            Path(base_path),
            output_path,
            "mix",
            source_name=f"{request.base_track} + {request.vocal_track}",
        )
        return {
            "status": "success",
            "file_path": str(output_path),
            "file_name": output_path.name,
            "alignment": info.get("applied", False),
            "arranged": bool(arrangement),
            "pieces": None if arrangement is None else arrangement["pieces"],
            "loudness": info.get("loudness", {}),
            "target_lufs": TARGET_LUFS,
            "note": (
                arrangement["explanation"] if arrangement else
                None if alignment else
                "No se aplicó cuadre: el tempo no era fiable o el ajuste era excesivo."
            ),
        }


def _mix_alignment(
    base_name: str, vocal_name: str, base_kind: str | None = None, vocal_kind: str | None = None
) -> dict | None:
    """Calcula el plan de cuadre de una pareja de pistas.

    Devuelve None si no es seguro cuadrar (groove poco fiable o ajuste
    demasiado grande): es preferible mezclar sin tocar a destrozarla.
    """
    try:
        base_groove = detect_groove(_find_audio(base_name, base_kind))
        vocal_groove = detect_groove(_find_audio(vocal_name, vocal_kind))
    except (ValueError, FileNotFoundError) as exc:
        logger.warning(f"No se pudo cuadrar automáticamente: {exc}")
        return None
    return plan_alignment(base_groove, vocal_groove)


@app.post("/audio/mix/plan")
async def audio_mix_plan(request: MixPlanRequest) -> dict[str, Any]:
    """Propone el ajuste para cuadrar las baterías, sin mezclar nada.

    Responde tempo y fase de cada pista y el ajuste exacto (ratio + desfase)
    que se aplicaría, para que el usuario lo vea antes de darle a MEZCLAR.
    """
    base_path = _find_audio(request.base_track, request.base_kind)
    vocal_path = _find_audio(request.vocal_track, request.vocal_kind)
    try:
        arrangement = await asyncio.to_thread(plan_vocal_arrangement, base_path, vocal_path, settings.mixer)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if arrangement:
        return {
            "plan": None,
            "arrange": {
                "pieces": arrangement["pieces"],
                "vocal_seconds": arrangement["vocal_seconds"],
                "base_seconds": arrangement["base_seconds"],
                "first_at": arrangement["placements"][0]["at"],
                "last_at": arrangement["placements"][-1]["at"],
            },
            "explanation": arrangement["explanation"],
        }
    plan = await asyncio.to_thread(
        _mix_alignment, request.base_track, request.vocal_track, request.base_kind, request.vocal_kind
    )
    if plan is None:
        return {
            "plan": None,
            "arrange": None,
            "explanation": (
                "No se puede cuadrar con seguridad (el tempo de alguna pista no "
                "es fiable o el ajuste sería enorme). Se mezclará sin tocar el tempo."
            ),
        }
    return {
        "plan": plan,
        "arrange": None,
        "explanation": (
            f"La base va a {plan['base_bpm']:.0f} bpm y la voz a "
            f"{plan['vocal_bpm']:.0f} bpm: se ajusta el tempo "
            f"×{plan['tempo_ratio']:.3f} y se desplaza la voz "
            f"{plan['delay_ms']:+.0f} ms para que la batería cuadre. "
            "El tono no cambia."
        ),
    }


@app.get("/audio/groove/{name}")
async def audio_groove(name: str, source_kind: str | None = None) -> dict[str, Any]:
    """Tempo y fase del golpe de una pista (lo que usa el cuadre y el remixer)."""
    try:
        return await asyncio.to_thread(detect_groove, _find_audio(name, source_kind))
    except HTTPException:
        raise
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _tempo_plan(mode: str, bpm: float | None, current_bpm: float) -> tuple[float, str]:
    """Traduce half | double | bpm al factor de ffmpeg. Otro modo es un error."""
    if mode == "bpm":
        if not bpm:
            raise ValueError("Indica el BPM objetivo")
        return float(bpm) / float(current_bpm), f"{round(bpm)}bpm"
    if mode == "double":
        return 2.0, "doble"
    if mode == "half":
        return 0.5, "medio"
    raise ValueError("mode debe ser half, double o bpm")


@app.post("/audio/tempo")
async def audio_tempo(request: TempoRequest) -> dict[str, Any]:
    """Fuerza el tempo: a un BPM concreto, a medio tiempo o a doble tiempo."""
    source = _find_audio(request.file_name, request.source_kind)
    current_bpm: float | None = None
    try:
        current = await asyncio.to_thread(detect_groove, source)
        current_bpm = float(current["bpm"])
    except (ValueError, FileNotFoundError) as exc:
        logger.warning(f"No se pudo medir el groove para tempo de {source.name}: {exc}")
        try:
            analysis = await asyncio.to_thread(analyze_audio, source)
            if analysis.get("bpm"):
                current_bpm = float(analysis["bpm"])
        except Exception as fallback_exc:  # noqa: BLE001
            logger.warning(f"Análisis de respaldo también falló: {fallback_exc}")
    if current_bpm is None or current_bpm <= 0:
        raise HTTPException(status_code=422, detail="No se pudo medir el tempo actual del audio para ajustarlo.") from None
    try:
        factor, marker = _tempo_plan(request.mode, request.bpm, current_bpm)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    stem = request.output_name or _derive_stem(request.file_name, marker)
    async with await _dsp_write_lock(stem):
        out = _unique_output_path(_safe_name(stem, DEFAULT_STEM), ".mp3")
        try:
            info = await asyncio.to_thread(force_tempo, source, out, factor)
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        _carry_ficha(source, out, "tempo")

        try:
            after = await asyncio.to_thread(detect_groove, out)
        except ValueError:
            after = None
        return {
            "status": "success",
            "source_bpm": current_bpm,
            "result_bpm": after["bpm"] if after else None,
            **info,
        }


@app.post("/audio/loop")
async def audio_loop(request: LoopRequest) -> dict[str, Any]:
    """Saca un loop. Sin segundos: N compases de 4/4 desde el primer golpe."""
    source = _find_audio(request.file_name, request.source_kind)
    meta: dict[str, Any] = {}
    if request.seconds is None:
        try:
            groove = await asyncio.to_thread(detect_groove, source)
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if float(groove.get("confidence") or 0) < MIN_GROOVE_CONFIDENCE:
            raise HTTPException(
                status_code=422,
                detail=(
                    "No hay un tempo claro para cortar los compases. "
                    "Sin un golpe medible no se puede afirmar cuántos son."
                ),
            )
        bars = int(settings.mixer.loop_bars)
        beats = int(settings.mixer.beats_per_bar)
        bpm = float(groove["bpm"])
        try:
            seconds = bars_duration_seconds(bpm, bars, beats)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not 1 < seconds <= 120:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"{bars} compases de {beats}/4 a {bpm:.0f} bpm duran {seconds:.1f} s, "
                    "fuera de 1–120 s."
                ),
            )
        start = first_beat_seconds(groove)
        duration = float(groove.get("duration_seconds") or 0)
        if start + seconds > duration + 0.05:
            left = max(0.0, duration - start)
            raise HTTPException(
                status_code=422,
                detail=(
                    f"No caben {bars} compases desde el golpe: hacen falta {seconds:.1f} s "
                    f"y desde {start:.2f} s quedan {left:.1f} s."
                ),
            )
        meta = {"bpm": round(bpm, 2), "bars": bars, "beats_per_bar": beats}
    else:
        seconds = float(request.seconds)
        start = float(request.start_seconds)

    stem = request.output_name or (
        f"{Path(request.file_name).stem}-loop{meta['bars']}c"
        if meta
        else f"{Path(request.file_name).stem}-loop{int(seconds)}s"
    )
    out = _unique_output_path(_safe_name(stem, DEFAULT_STEM), ".mp3")
    try:
        info = await asyncio.to_thread(make_loop, source, out, seconds, start)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    _carry_ficha(source, out, "loop")
    return {"status": "success", "source": source.name, **meta, **info}


@app.post("/audio/crossfade")
async def audio_crossfade(request: CrossfadeRequest) -> dict[str, Any]:
    """Funde 2 o más pistas igualando su tempo y su volumen (mezcla de DJ)."""
    if len(request.tracks) < 2:
        raise HTTPException(status_code=400, detail="Indica al menos dos pistas")
    kinds = request.track_kinds or []
    if kinds and len(kinds) != len(request.tracks):
        raise HTTPException(status_code=400, detail="track_kinds tiene que traer un kind por pista")
    sources = [
        _find_audio(name, kinds[i] if i < len(kinds) else None)
        for i, name in enumerate(request.tracks)
    ]
    stem = request.output_name or f"crossfade-{len(sources)}"
    async with await _dsp_write_lock(stem):
        out = _unique_output_path(_safe_name(stem, DEFAULT_STEM), ".mp3")
        try:
            info = await asyncio.to_thread(crossfade, sources, out, request.fade_seconds)
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        _carry_ficha(
            sources[0],
            out,
            "crossfade",
            source_name=" + ".join(path.name for path in sources),
        )
        return {
            "status": "success",
            "tracks_used": sources,
            "loudness": await asyncio.to_thread(measure_loudness, out),
            **info,
        }


remix_jobs: dict[str, dict[str, Any]] = {}


def _vocal_base_mode(request: AiRemixRequest) -> str:
    """Base del modo voz: solo texto ("prompt") o cover ("cover").

    Vacío = configuración. Un valor desconocido no se convierte en otro modo:
    se rechaza para que el preview y la ejecución nunca hagan cosas distintas.
    """
    mode = request.base_mode or settings.generation.vocal_base_mode
    if mode not in {"prompt", "cover"}:
        raise MusicEngineError(f"Modo de base desconocido: {mode}")
    return mode


def _prepare_ai_generation(
    request: AiRemixRequest,
    source: Path,
    groove: dict,
    key_info: dict | None = None,
    cover_source: Path | None = None,
) -> GenerationRequest:
    """Preparación compartida por preview, admisión y ejecución legacy."""
    if request.seed is not None:
        limits = settings.remix.parameters["seed"]
        if not limits["min"] <= request.seed <= limits["max"]:
            raise MusicEngineError(f"seed debe estar entre {limits['min']} y {limits['max']}")
    caption = style_for_engine(request.prompt, settings)
    if request.pattern:
        # El patrón de batería viaja delante del estilo, en inglés, igual que
        # en la secuencia: el motor recibe la rejilla como texto (R20.F).
        caption = step_caption(caption, request.pattern, config=settings.remix,
                               beats_per_bar=settings.mixer.beats_per_bar)
    if request.mode == "voz":
        measured_bpm = float(groove.get("bpm") or 0)
        base_bpm = int(round(request.bpm)) if request.bpm else (int(round(measured_bpm)) or None)
        source_s = float(groove.get("duration_seconds") or 0)
        duration = request.duration_seconds if request.duration_seconds is not None else min(
            source_s or settings.generation.duration_seconds, settings.generation.max_duration_seconds)
        # La tonalidad solo viaja cuando la estimación es fiable.
        key_scale = (key_info or {}).get("key") if (key_info or {}).get("confident") else None
        base_mode = _vocal_base_mode(request)
        if base_mode == "prompt":
            # Decisión 2026-12-07: el prompt manda. La base se genera desde
            # cero (text2music) con BPM y tonalidad medidos; después la voz se
            # cuadra/transpone contra lo que la base haya medido de verdad.
            return GenerationRequest(prompt=caption,
                                     constraint_prompt=style_caption(request.prompt),
                                     instrumental=True, duration_seconds=duration, bpm=base_bpm,
                                     key_scale=key_scale, guidance_scale=request.guidance_scale,
                                     model=settings.generation.remix_model, task_type="text2music",
                                     source_path=None, cover_strength=None,
                                     external_voice=True, seed=request.seed,
                                     batch_size=settings.generation.vocal_base_batch_size)
        # "cover": reestiliza el instrumental separado y hereda acordes y
        # melodía. Obedece menos al prompt que la base desde texto.
        strength = (settings.generation.vocal_base_cover_strength
                    if request.cover_strength is None else float(request.cover_strength))
        return GenerationRequest(prompt=caption,
                                 constraint_prompt=style_caption(request.prompt),
                                 instrumental=True, duration_seconds=duration, bpm=base_bpm,
                                 key_scale=key_scale, guidance_scale=request.guidance_scale,
                                 model=settings.generation.remix_model, task_type="cover",
                                 source_path=str(cover_source or source), cover_strength=strength,
                                 external_voice=True, seed=request.seed,
                                 batch_size=settings.generation.vocal_base_batch_size)
    return GenerationRequest(prompt=caption,
                             constraint_prompt=style_caption(request.prompt), lyrics=request.lyrics,
                             instrumental=request.instrumental, duration_seconds=request.duration_seconds,
                             bpm=int(round(request.bpm)) if request.bpm else None,
                             seed=request.seed,
                             guidance_scale=request.guidance_scale,
                             model=settings.generation.remix_model, task_type="cover",
                             source_path=str(source), cover_strength=(settings.generation.remix_cover_strength
                             if request.cover_strength is None else request.cover_strength))


# Caché de mediciones de groove: LRU acotada (64) y no un FIFO ciego: una
# canción que se vuelve a abrir no debe expulsar antes de tiempo.
_groove_cache: OrderedDict[tuple[str, float], tuple[dict, str | None]] = OrderedDict()


async def _cached_detect_groove(source: Path) -> tuple[dict, str | None]:
    key = (str(source.resolve()), source.stat().st_mtime if source.exists() else 0.0)
    cached = _groove_cache.get(key)
    if cached is not None:
        _groove_cache.move_to_end(key)
        return cached[0], cached[1]
    groove_error: str | None = None
    try:
        groove = await asyncio.to_thread(detect_groove, source)
    except (ValueError, FileNotFoundError) as exc:
        groove_error = str(exc)
        logger.warning(f"No se pudo medir el groove de {source.name}: {exc}")
        try:
            analysis = await asyncio.to_thread(analyze_audio, source)
            groove = {
                "bpm": analysis.get("bpm"),
                "duration_seconds": analysis.get("duration_seconds"),
                "confidence": 0.0,
                "phase_ms": 0.0,
                "period_ms": None,
            }
        except (ValueError, OSError, RuntimeError, CouldntDecodeError) as fallback_exc:
            # Fallo esperado de audio/IO: se degrada y se registra con detalle.
            logger.warning(f"Análisis de respaldo también falló para {source.name}: {fallback_exc!r}")
            try:
                from pydub import AudioSegment
                audio = await asyncio.to_thread(lambda: AudioSegment.from_file(str(source)))
                groove = {
                    "bpm": None,
                    "duration_seconds": round(len(audio) / 1000.0, 2),
                    "confidence": 0.0,
                    "phase_ms": 0.0,
                    "period_ms": None,
                }
            except (OSError, RuntimeError, CouldntDecodeError) as last_exc:
                logger.warning(f"No se pudo leer el audio de respaldo {source.name}: {last_exc!r}")
                groove = {
                    "bpm": None,
                    "duration_seconds": None,
                    "confidence": 0.0,
                    "phase_ms": 0.0,
                    "period_ms": None,
                }
    _groove_cache[key] = (groove, groove_error)
    _groove_cache.move_to_end(key)
    while len(_groove_cache) > settings.remix.groove_cache_entries:
        _groove_cache.popitem(last=False)
    return groove, groove_error


# Tonalidad estimada de la fuente, cacheada igual que el groove: el preview y
# la ejecución deben ver EXACTAMENTE la misma estimación (nada de medir dos
# veces y que el envío diga otra cosa).
_key_cache: OrderedDict[tuple[str, int], tuple[dict | None, str | None]] = OrderedDict()


async def _cached_detect_key(source: Path) -> tuple[dict | None, str | None]:
    try:
        stamp = source.stat().st_mtime_ns if source.exists() else 0
    except OSError:
        stamp = 0
    cache_key = (str(source.resolve()), stamp)
    cached = _key_cache.get(cache_key)
    if cached is not None:
        _key_cache.move_to_end(cache_key)
        return cached[0], cached[1]
    error: str | None = None
    try:
        info = await asyncio.to_thread(
            detect_key,
            source,
            max_seconds=settings.remix.key_analysis_seconds,
            min_correlation=settings.remix.key_min_correlation,
            min_margin=settings.remix.key_min_margin,
            min_frames=settings.remix.key_min_frames,
        )
    except (ValueError, FileNotFoundError, OSError, RuntimeError, CouldntDecodeError) as exc:
        info, error = None, str(exc)
        logger.warning(f"No se pudo estimar la tonalidad de {source.name}: {exc}")
    _key_cache[cache_key] = (info, error)
    _key_cache.move_to_end(cache_key)
    while len(_key_cache) > settings.remix.groove_cache_entries:
        _key_cache.popitem(last=False)
    return info, error


async def _measure_project_key(path: Path) -> dict:
    """Tonalidad de la fuente para full/region/groups, con la caché del preview.

    Devuelve siempre un dict: la estimación o, si no hubo, `confident: False`
    con el motivo real. El runtime decide si viaja al motor y qué declarar.
    """
    info, error = await _cached_detect_key(path)
    if info is not None:
        return info
    return {"confident": False, "key": None, "error": error or "sin material tonal"}


async def _vocal_base_key(
    source: Path, base_path: Path
) -> tuple[dict | None, str | None, str | None]:
    """Tonalidad de referencia del modo voz: el instrumental separado.

    La mezcla con la voz puede no dar tramas suficientes para estimar el
    tono (2026-12-06, «Serafin»: «3 de 5»); el stem sin voz sí puede darlas.
    Si el stem tampoco llega al umbral, se conserva el intento sobre la
    mezcla original. Nunca se inventa una tonalidad ni se envía una no
    confiable al motor.
    """
    base_key, base_error = await _cached_detect_key(base_path)
    if base_key and base_key.get("confident"):
        return base_key, base_error, "instrumental"
    mix_key, mix_error = await _cached_detect_key(source)
    if mix_key and mix_key.get("confident"):
        return mix_key, base_error, "mezcla original (respaldo)"
    return None, base_error or mix_error, None


async def _prepare_ai_preview(request: AiRemixRequest):
    source = _find_audio(request.file_name, request.source_kind)
    groove, groove_error = await _cached_detect_groove(source)
    key_info, key_error = (await _cached_detect_key(source)) if request.mode == "voz" else (None, None)
    try:
        generation = await asyncio.to_thread(
            _prepare_ai_generation, request, source, groove, key_info
        )
        prepared = music.preview(generation)
    except (ValueError, FileNotFoundError, MusicEngineError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if groove_error is not None:
        prepared.setdefault("warnings", []).append(
            f"No se pudo medir el groove de la fuente ({groove_error}); "
            "se usará la duración y el BPM disponibles para generar la base."
        )
    for warning in translation_warnings(request.prompt, generation.prompt or ""):
        if warning not in prepared.setdefault("warnings", []):
            prepared["warnings"].append(warning)
    prepared["operations"] = {"mode": request.mode, "source": source.name,
                              "source_kind": request.source_kind,
                              "source_duration_seconds": groove.get("duration_seconds"),
                              "source_bpm_measured": groove.get("bpm"),
                              "source_bpm_confidence": groove.get("confidence"),
                              "source_key": key_info,
                              "separation_required": request.mode == "voz",
                              "voice": "source_recording" if request.mode == "voz" else "resynthesized"}
    prepared["provenance"]["model"] = "configuration"
    if "audio_cover_strength" in prepared["provenance"]:
        prepared["provenance"]["audio_cover_strength"] = "request" if request.cover_strength is not None else "configuration"
    if request.mode == "voz":
        prepared["provenance"]["bpm"] = "request" if request.bpm else "source_analysis"
        prepared["provenance"]["audio_duration"] = "request" if request.duration_seconds is not None else "source_duration"
        prepared["provenance"]["lyrics"] = "instrumental_base_contract"
        base_mode = _vocal_base_mode(request)
        prepared["provenance"]["task_type"] = (
            "voice_base_text2music_contract" if base_mode == "prompt"
            else "voice_base_cover_contract")
        if base_mode == "cover":
            # La separación ocurre al ejecutar: el cover oirá el instrumental
            # separado, no la mezcla con la voz. El preview no inventa una ruta.
            prepared["provenance"]["src_audio_path"] = "pending_derived_material"
            prepared["effective_parameters"]["src_audio_path"] = None
            prepared["pending_material"] = [{
                "parameter": "src_audio_path", "path": None,
                "why": "El cover oye el instrumental separado; la separación ocurre al ejecutar.",
            }]
        else:
            # La base sale solo del texto: no hay fuente que copiar. La ruta
            # del stem separado no se envía al motor como audio de origen.
            prepared["provenance"]["src_audio_path"] = "prompt_only"
            prepared["effective_parameters"].pop("src_audio_path", None)
            prepared.pop("pending_material", None)
        if key_info and key_info.get("confident"):
            prepared["provenance"]["key_scale"] = "source_analysis"
        else:
            prepared["provenance"]["key_scale"] = "not_detected"
        if base_mode == "cover":
            prepared["warnings"].append(
                "La base se genera como cover del instrumental separado: conserva acordes "
                "y melodía para que la voz encaje, y no oye tu voz original."
            )
            measured_source = float(groove.get("bpm") or 0)
            target = (int(round(request.bpm)) if request.bpm
                      else int(round(measured_source)) or None)
            if target and measured_source > 0:
                ratio = target / measured_source
                if abs(ratio - 1.0) > 1e-9:
                    prepared["warnings"].append(
                        f"El cover hereda el tempo de su audio: el instrumental separado "
                        f"se estirará ×{ratio:.3f} ({measured_source:.2f} → {target} bpm) "
                        "antes de enviarlo. Un estirado grande puede sonar procesado "
                        "y tu voz puede quedar marcada sin cuadrar."
                    )
        else:
            prepared["warnings"].append(
                "La base se genera solo desde el texto: el estilo manda. Después se miden "
                "su tempo y su tonalidad reales para cuadrar tu voz; si no coinciden, la "
                "mezcla se marca."
            )
        prepared["warnings"].append("La separación de voz es estimada. Su arreglo y alineación sobre la base se miden en el audio generado y se registran después.")
        if request.lyrics:
            prepared["warnings"].append("La letra nueva no se usa al conservar la grabación original de voz.")
        if key_info and key_info.get("confident"):
            prepared["warnings"].append(
                f"Tonalidad estimada de la fuente: {key_info['key']} "
                f"(correlación {key_info['correlation']:.2f}). Al ejecutar se mide sobre "
                "el instrumental separado y se envía al motor solo si sigue siendo fiable."
            )
        else:
            if key_info:
                detail = (
                    f"la estimación {key_info['key']} no llegó al umbral "
                    f"(margen {key_info['margin']:.2f}, correlación "
                    f"{key_info['correlation']:.2f}, {key_info['frames']} tramas)"
                )
            elif key_error:
                detail = key_error
            else:
                detail = "sin medición"
            prepared["warnings"].append(
                f"En el preview no hay instrumental separado ({detail}); al ejecutar se "
                "medirá su tonalidad y se enviará al motor solo si es fiable. Si no lo es, "
                "la base elegirá la suya."
            )
    return source, groove, prepared


@app.post("/audio/remix/ai/preview")
async def audio_remix_ai_preview(request: AiRemixRequest) -> dict[str, Any]:
    return (await _prepare_ai_preview(request))[2]


@app.post("/audio/remix/ai")
async def audio_remix_ai(request: AiRemixRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
    """Remix con IA en pasos visibles: separa la voz, reestiliza y mezcla.

    Es lo que pide un bootleg: la misma voz sobre un cover de la mezcla
    original (conserva acordes y melodía). Cada paso se refleja en
    `phase`/`events` para que la UI nunca parezca colgada.
    """
    source, groove, prepared = await _prepare_ai_preview(request)
    if (busy := _gpu_busy()):
        raise HTTPException(status_code=409, detail=busy)
    await engine_lifecycle.ensure_awake()
    health = await music.health()
    if not health.get("reachable"):
        raise HTTPException(
            status_code=503,
            detail="El motor de música no está activo. Abre Musicia.exe y vuelve a intentarlo.",
        )
    # health cede el bucle; otra petición puede haber reservado la GPU.
    # Revalidar y registrar sin ningún await entre ambas acciones.
    if busy := _gpu_busy():
        raise HTTPException(status_code=409, detail=busy)

    job_id = uuid.uuid4().hex
    stem = _safe_name(request.output_name or Path(request.file_name).stem, DEFAULT_STEM)
    _remember(remix_jobs, job_id, {
        "job_id": job_id,
        "status": "running",
        "phase": "Preparando",
        "events": [],
        "source": source.name,
        "source_dir": "uploads" if _uploads_dir().resolve() in source.resolve().parents else "outputs",
        "prompt": request.prompt,
        "base_bpm": groove["bpm"],
        "started": time.monotonic(),
        "created_at": _now(),
        "effective_parameters": prepared["effective_parameters"],
        "provenance": prepared["provenance"], "warnings": prepared["warnings"],
        "operations": prepared["operations"],
        "engine_active": False,
    })
    background_tasks.add_task(_run_ai_remix, job_id, source, request, groove, Path(stem).stem)
    return {"status": "accepted", "job_id": job_id, "base_bpm": groove["bpm"]}


def _vocal_base_tempo_attempts(value: Any) -> int:
    """Muestras de base permitidas en modo voz: una y sus reintentos.

    Es configuración (`generation.vocal_base_tempo_attempts`), no un número
    mágico: 3 significa una base y dos reintentos si no obedece al tempo.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise MusicEngineError("vocal_base_tempo_attempts debe ser un entero ≥ 1")
    return value


def _tempo_obeys(measured: dict | None, target_bpm: float | None,
                 tolerance_bpm: float) -> bool | None:
    """¿La base medida obedece al BPM pedido? None = no había BPM que exigir.

    La tolerancia es absoluta (config `tempo_verify_tolerance_bpm`) y se aplica
    sobre la octava más cercana (x1, x2, /2): dos detectores pueden fijar la
    misma rejilla a la mitad o al doble sin que el tempo sea otro. Una relación
    que no sea de octava no se fuerza. Una base sin pulso medible no acredita
    el tempo pedido: cuenta como que no cumple.
    """
    if target_bpm is None:
        return None
    if isinstance(tolerance_bpm, bool) or not isinstance(tolerance_bpm, (int, float)) \
            or tolerance_bpm < 0:
        raise MusicEngineError("La tolerancia de verificación BPM debe ser no negativa")
    if not measured:
        return False
    try:
        bpm = nearest_octave_bpm(float(measured["bpm"]), float(target_bpm))
    except (KeyError, TypeError, ValueError):
        return False
    return abs(bpm - float(target_bpm)) <= float(tolerance_bpm)


def _select_tempo_attempt(take: list[tuple], attempt: int, attempts: int,
                          target_bpm: float | None) -> tuple[list[tuple], str | None, bool]:
    """Qué base se publica tras medir un intento y si hay que pedir otra.

    Devuelve (bases elegidas, estado, ¿otro intento?). Un lote se conserva
    entero si alguna toma obedece; si ninguna lo hace y quedan intentos, se
    pide otra muestra; agotados, se publica la última con su medida real
    («last_marked», decisión del usuario 2026-12-08).
    """
    if (isinstance(attempt, bool) or isinstance(attempts, bool)
            or not isinstance(attempt, int) or not isinstance(attempts, int)
            or attempts < 1 or not 1 <= attempt <= attempts):
        raise MusicEngineError("Intento fuera del rango configurado")
    if target_bpm is None:
        return take, "not_requested", False
    obeying = [item for item in take if item[3] is not False]
    if obeying:
        state = "compliant" if len(obeying) == len(take) else "compliant_partial"
        return obeying, state, False
    if attempt >= attempts:
        return take, "last_marked", False
    return take, None, True


async def _measure_base_tempo(path: Path) -> tuple[dict | None, str | None]:
    """BPM de la base generada: envolvente de mezcla y, si falla, ataques.

    La base de una voz no es una mezcla: si su envolvente es una meseta, la
    rejilla de golpes mide el pulso sobre los ataques. Devuelve la medida y,
    solo si ninguna de las dos mide, el motivo real.
    """
    try:
        return await asyncio.to_thread(detect_groove, path), None
    except (ValueError, FileNotFoundError) as exc:
        envelope_error = str(exc)
    try:
        return await asyncio.to_thread(detect_beat, path), None
    except (ValueError, FileNotFoundError) as exc:
        return None, f"{envelope_error}; rejilla de golpes: {exc}"


async def _mezclar_voz_en_base(
    base_path: Path,
    vocals_path: Path,
    source_groove: dict,
    mix_name: str,
    step: Any,
    source_key: dict | None = None,
) -> tuple[Path, dict]:
    """Cuadra la voz separada sobre la base REAL que ha sonado (modo voz).

    Mide la base (BPM, fase y tonalidad) y la voz; si la base cambió de
    tonalidad, transpone la voz al tono de la base (dentro del límite) sin
    cambiar su tempo. Marca `key_match`/`tempo_match` para que la variante se
    publique con aviso, nunca se descarta. Sin medidas fiables no se estira
    ni se desplaza nada: se mezcla y se declara.

    Si `detect_groove` rechaza la base (la meseta de una mezcla densa), se mide
    la rejilla con `detect_beat` antes de renunciar al cuadre: el pulso de una
    base generada se mide mejor sobre sus ataques que sobre su envolvente RMS.
    """
    base_groove: dict | None = None
    base_error: str | None = None
    base_origin = "detect_groove"
    vocal_groove: dict | None = None
    vocal_origin = "voz separada"
    vocal_error: str | None = None
    try:
        base_groove = await asyncio.to_thread(detect_groove, base_path)
    except (ValueError, FileNotFoundError) as exc:
        base_error = str(exc)
        # La envolvente RMS de una base generada densa es una meseta y el
        # detector de groove la rechaza con razón. La rejilla de golpes mide
        # el pulso sobre los ataques; si es fiable, la voz se cuadra con ella.
        try:
            base_groove = await asyncio.to_thread(detect_beat, base_path)
            base_origin = "beat_tracker"
        except (ValueError, FileNotFoundError) as beat_exc:
            base_error = f"{base_error}; rejilla de golpes: {beat_exc}"
    base_key, base_key_error = await _cached_detect_key(base_path)
    relation = (
        key_relation(source_key, base_key)
        if source_key and source_key.get("confident")
        and base_key and base_key.get("confident")
        else None
    )
    key_match = relation["compatible"] if relation else None
    tempo_match = None
    if base_groove and float(source_groove.get("confidence") or 0) >= MIN_GROOVE_CONFIDENCE:
        tempo_match = abs(
            float(base_groove["bpm"]) - float(source_groove["bpm"])
        ) <= settings.remix.tempo_verify_tolerance_bpm
    if base_groove and base_origin == "beat_tracker":
        step(
            f"La base no dio pulso con la envolvente de mezcla ({base_error}). "
            f"La rejilla de golpes sí: {base_groove['bpm']:.2f} bpm "
            f"(confianza {base_groove['confidence']:.2f}), "
            f"fase {base_groove['phase_ms']:+.1f} ms. La voz se cuadra con esa rejilla."
        )
    elif base_groove:
        step(
            f"Base medida de verdad: {base_groove['bpm']:.2f} bpm "
            f"(confianza {base_groove['confidence']:.2f}), "
            f"fase {base_groove['phase_ms']:+.1f} ms."
        )
    else:
        step(f"La base no dio un pulso fiable ({base_error}); no se da por bueno el BPM pedido.")
    if base_key:
        step(f"Tonalidad medida de la base: {base_key['key']} "
             f"(correlación {base_key['correlation']:.2f}"
             f"{', confiada' if base_key.get('confident') else ', no confiada'}).")
    elif base_key_error:
        step(f"No se pudo medir la tonalidad de la base ({base_key_error}).")

    # Transposición de la VOZ al tono de la base (solo si ambas son fiables).
    shift = 0
    transposed: Path | None = None
    if relation and relation.get("compatible") is False and relation.get("semitones"):
        candidate = int(relation["semitones"])
        limit = int(settings.remix.vocal_transpose_max_semitones)
        if abs(candidate) <= limit:
            temp = _unique_output_path(
                _safe_name(f"{vocals_path.stem}-tono{candidate:+d}", DEFAULT_STEM), ".wav"
            )
            try:
                await asyncio.to_thread(
                    pitch_shift, vocals_path, temp, candidate,
                    settings.remix.sample_rate,
                )
                transposed, shift = temp, candidate
                step(
                    f"Tonalidad distinta: base {base_key['key']} y fuente "
                    f"{source_key['key']}. Transpongo la voz {candidate:+d} semitonos "
                    "sin cambiar su tempo."
                )
            except (ValueError, RuntimeError) as exc:
                step(f"No se pudo transponer la voz ({exc}); se marca y se mezcla sin tocar.")
        else:
            step(
                f"Tonalidad distinta: base {base_key['key']} y fuente {source_key['key']}. "
                f"El ajuste sería {candidate:+d} semitonos, fuera del límite "
                f"±{limit}; no se toca la voz."
            )
    elif relation and relation.get("compatible"):
        step(
            f"Tonalidad compatible: fuente {source_key['key']} y base "
            f"{base_key['key']} ({relation['relation']})."
        )
    elif base_key and source_key and not (base_key.get("confident") and source_key.get("confident")):
        step("Sin comparación tonal fiable: falta confianza en la base o en la fuente.")

    vocal_for_mix = transposed or vocals_path
    try:
        try:
            vocal_groove = await asyncio.to_thread(detect_groove, vocal_for_mix)
        except (ValueError, FileNotFoundError) as exc:
            vocal_error = str(exc)
            if float(source_groove.get("confidence") or 0) >= MIN_GROOVE_CONFIDENCE:
                vocal_groove, vocal_origin = source_groove, "mezcla original (respaldo)"
        if vocal_groove:
            step(f"Voz medida en {vocal_origin}: {vocal_groove['bpm']:.2f} bpm "
                 f"(confianza {float(vocal_groove.get('confidence') or 0):.2f}).")
        else:
            step(f"La voz no dio un pulso fiable ({vocal_error}); no se puede cuadrar con datos.")

        alignment = plan_alignment(base_groove, vocal_groove) if base_groove and vocal_groove else None
        octave = None
        if (alignment is None and base_groove and vocal_groove
                and float(base_groove.get("confidence") or 0) >= MIN_GROOVE_CONFIDENCE
                and float(vocal_groove.get("confidence") or 0) >= MIN_GROOVE_CONFIDENCE):
            try:
                octave = octave_relation(
                    float(base_groove["bpm"]), float(vocal_groove["bpm"]),
                    settings.mixer.octave_match_tolerance,
                )
            except ValueError as exc:
                step(f"No se pudo comparar el tempo por octava ({exc}).")
        if octave:
            tempo_match = True

        measured_bpm = float(base_groove["bpm"]) if base_groove else None

        def _arrangement() -> dict | None:
            return plan_vocal_arrangement(
                base_path, vocal_for_mix, settings.mixer, base_bpm=measured_bpm
            )

        try:
            arrangement = await asyncio.to_thread(_arrangement)
        except ValueError as exc:
            raise MusicEngineError(str(exc)) from exc
        mixed = _unique_output_path(_safe_name(mix_name, DEFAULT_STEM), ".mp3")
        marks = {
            "base_groove": base_groove,
            "base_groove_origin": base_origin if base_groove else None,
            "vocal_groove": vocal_groove,
            "vocal_groove_origin": vocal_origin,
            "base_key": base_key,
            "source_key": source_key,
            "key_match": key_match,
            "tempo_match": tempo_match,
            "tempo_octave": octave,
            "transpose_semitones": shift,
            "harmonically_aligned": (
                True if key_match or shift else False if key_match is False else None
            ),
        }
        if arrangement:
            step(arrangement["explanation"])
            info = await asyncio.to_thread(
                MixerService.arrange_vocals,
                str(base_path),
                str(vocal_for_mix),
                str(mixed),
                arrangement,
                normalize_lufs=True,
                fade_s=settings.mixer.vocal_slice_fade_s,
                peak_limit_dbfs=settings.remix.peak_limit_dbfs,
            )
            info.update(marks)
            return mixed, info

        if octave:
            measured_side = "la mitad" if octave == "half" else "el doble"
            step(
                f"Tempo compatible por octava: base {float(base_groove['bpm']):.2f} bpm y voz "
                f"{float(vocal_groove['bpm']):.2f} bpm (la voz se midió a {measured_side} del pulso). "
                "Coinciden: se mezcla sin estirar ni inventar fase."
            )
        elif alignment is None:
            if base_groove is None:
                reason = f"la base no se pudo medir ({base_error})"
            elif vocal_groove is None:
                reason = f"la voz no se pudo medir ({vocal_error})"
            else:
                ratio = float(base_groove["bpm"]) / float(vocal_groove["bpm"])
                reason = (
                    f"la base va a {float(base_groove['bpm']):.2f} bpm y la voz a "
                    f"{float(vocal_groove['bpm']):.2f} bpm: el ajuste sería ×{ratio:.2f}, "
                    f"fuera de ×{MIN_TEMPO_RATIO:.2f}–×{MAX_TEMPO_RATIO:.2f}"
                )
            step(f"Sin cuadre: {reason}. Se mezcla sin estirar; no se inventa fase.")
        else:
            step(
                f"Cuadre medido: base {alignment['base_bpm']:.2f} bpm y voz "
                f"{alignment['vocal_bpm']:.2f} bpm → ×{alignment['tempo_ratio']:.4f}, "
                f"desfase {alignment['delay_ms']:+.1f} ms."
            )
        info = await asyncio.to_thread(
            MixerService.mix_tracks,
            str(base_path),
            str(vocal_for_mix),
            str(mixed),
            alignment=alignment,
            normalize_lufs=True,
            peak_limit_dbfs=settings.remix.peak_limit_dbfs,
        )
        info.update(marks)
        return mixed, info
    finally:
        if transposed is not None:
            transposed.unlink(missing_ok=True)


async def _modo_conservar_voz(
    job_id: str,
    job: dict[str, Any],
    source: Path,
    request: AiRemixRequest,
    groove: dict,
    stem: str,
    step: Any,
    on_update: Any,
) -> None:
    """Modo voz (spec/02 [R5]): tu voz se conserva y la música se reestiliza.

    Separa la voz (demucs), reestiliza el INSTRUMENTAL separado como cover
    con el SFT al tempo y la tonalidad medidos (la base hereda acordes y
    melodía, sin oír la voz original) y la cuadra debajo de la voz con el
    groove REAL de la base; si la base cambió de tono, transpone la voz
    dentro del límite. La letra no se usa: la voz la pone tu grabación. Las
    variantes del batch se mezclan todas y se marcan; el usuario elige en
    BIBLIOTECA.
    """
    started = job.get("started") or time.monotonic()
    step("Modo conservar voz: separo tu voz y reestilizo tu instrumental como cover.")
    if (request.lyrics or "").strip():
        step("En este modo la letra no se usa: la voz la pone tu grabación.")
    step("Separando la voz de la pista original…")
    # demucs es un proceso largo. Si corre en el bucle de la API,
    # /health no contesta y la pastilla dice APAGADO con el motor vivo.
    stems = await asyncio.to_thread(
        SeparatorService.separate, source, settings.outputs_dir, f"{stem}-orig",
        lambda: bool(job.get("cancelled")), settings.remix,
    )
    _throw_if_cancelled(job)
    vocals_path = settings.outputs_dir / stems["vocals"]
    _carry_ficha(source, vocals_path, "vocals")
    # La base separada por demucs también lleva ficha: sin ella aparece en
    # BIBLIOTECA como una versión final cuando es una pieza intermedia.
    _carry_ficha(source, settings.outputs_dir / stems["base"], "instrumental")
    step(f"Voz separada ({stems['device']}): se guarda aparte y mezclada.")
    measured_bpm = float(groove.get("bpm") or 0)
    base_bpm = int(round(request.bpm)) if request.bpm else (int(round(measured_bpm)) or None)
    if base_bpm:
        step(f"La base nueva se pide a {base_bpm} bpm ({'tu tempo' if request.bpm else 'el medido de tu tema'}).")
    else:
        step("Sin tempo fiable: la base sale al aire que le dé el estilo.")
    key_info, key_error, key_origin = await _vocal_base_key(
        source, settings.outputs_dir / stems["base"]
    )
    if key_info and key_info.get("confident"):
        step(f"Tonalidad estimada de {key_origin}: {key_info['key']} "
             f"(correlación {key_info['correlation']:.2f}); el cover la recibe.")
    else:
        reason = f" ({key_error})" if key_error else ""
        step(f"Sin tonalidad fiable{reason}: la base elegirá la suya y se medirá el resultado.")
    base_mode = _vocal_base_mode(request)
    cover_source = settings.outputs_dir / stems["base"] if base_mode == "cover" else None
    cover_stretch: dict[str, Any] | None = None
    if base_mode == "cover" and base_bpm and measured_bpm > 0:
        # El cover hereda el tempo del audio de origen (medido: 121 -> ~122
        # aunque se pidieran 160): el campo bpm y la caption no lo cambian.
        # Se estira el instrumental separado con atempo al BPM pedido antes
        # del cover, dentro del límite configurado, y la ratio se declara.
        ratio = base_bpm / measured_bpm
        stretch_limit = settings.generation.vocal_base_cover_stretch_max_ratio
        if isinstance(stretch_limit, bool) or not isinstance(stretch_limit, (int, float)) \
                or not 1.0 <= float(stretch_limit):
            raise MusicEngineError(
                "vocal_base_cover_stretch_max_ratio debe ser un número ≥ 1")
        if ratio > float(stretch_limit) or ratio < 1.0 / float(stretch_limit):
            step(f"Sin estirar la fuente del cover: {ratio:.2f}× desde "
                 f"{measured_bpm:.2f} bpm queda fuera del límite "
                 f"±{float(stretch_limit):g}×; la base sale al tempo del "
                 "instrumental separado y se marca.")
        elif abs(ratio - 1.0) > 1e-9:
            stretched = _unique_output_path(
                _safe_name(f"{stem}-base-tempo{base_bpm}", DEFAULT_STEM), ".mp3")
            await asyncio.to_thread(force_tempo, cover_source, stretched, ratio)
            _carry_ficha(cover_source, stretched, "instrumental")
            cover_source = stretched
            cover_stretch = {"from_bpm": round(measured_bpm, 2),
                             "to_bpm": base_bpm, "ratio": round(ratio, 4)}
            step(f"Instrumental separado estirado ×{ratio:.3f} "
                 f"({measured_bpm:.2f} → {base_bpm} bpm) antes del cover: "
                 "el cover hereda el tempo de su audio de origen.")
            job["vocal_base_cover_stretch"] = cover_stretch
    attempts = _vocal_base_tempo_attempts(settings.generation.vocal_base_tempo_attempts)
    seed_max = int(settings.remix.parameters["seed"]["max"])
    target_bpm = base_bpm
    take: list[tuple[Path, Any, dict | None, bool | None]] = []
    job["vocal_base_tempo"] = {
        "requested_bpm": target_bpm,
        "tolerance_bpm": settings.remix.tempo_verify_tolerance_bpm,
        "attempts_allowed": attempts,
        "attempts": [],
        "selected": None,
    }
    for draw in range(attempts):
        generation = await asyncio.to_thread(
            _prepare_ai_generation, request, source, groove, key_info, cover_source,
        )
        if draw:
            # Semilla nueva por intento: repetir la misma muestra devolvería
            # el mismo audio y gastaría una generación sin probar otra toma.
            generation.seed = replacement_request_seed(
                request.seed, int(generation.batch_size or 1), draw, seed_max)
        duration = generation.duration_seconds
        if draw:
            step(f"Intento {draw + 1}/{attempts}: pido otra base a {target_bpm} bpm "
                 "(la anterior no obedeció al tempo pedido).")
        elif base_mode == "cover":
            step(f"Cover del instrumental separado con fuerza {generation.cover_strength:g} "
                 f"({duration:g} s): hereda acordes y melodía sin oír tu voz.")
        else:
            step(f"Base nueva desde el texto ({duration:g} s): el prompt manda; "
                 "tempo y tonalidad se miden después para cuadrar tu voz.")
        if target_bpm:
            step(f"Verificación del tempo: se exige {target_bpm} bpm "
                 f"±{settings.remix.tempo_verify_tolerance_bpm:g} y se mide la base real.")
        job["effective_parameters"] = music.build_payload(generation)
        job["engine_active"] = True
        try:
            task_id, _ = await music.submit(generation)
            job["engine_task_id"] = task_id
            _save_history()
            final = await music.wait(task_id, on_update=on_update)
        finally:
            job["engine_active"] = False
        _throw_if_cancelled(job)
        if not final.succeeded:
            raise MusicEngineError(final.error or "El motor terminó con error")
        tracks = [item for item in final.tracks if item.file]
        if not tracks:
            raise MusicEngineError("El motor no devolvió audio")
        attempt_take: list[tuple[Path, Any, dict | None, bool | None]] = []
        entries: list[dict] = []
        for index, track in enumerate(tracks):
            suffix = "" if len(tracks) == 1 else f"-v{index + 1}"
            extra = "" if draw == 0 else f"-intento{draw + 1}"
            base_path = _unique_output_path(
                _safe_name(f"{stem}-base{extra}{suffix}", DEFAULT_STEM), ".mp3")
            await music.download(track.file, base_path)
            # La base es pieza intermedia (la final es la mezcla con tu voz):
            # task "instrumental" para que BIBLIOTECA la aparte de las finales.
            _carry_ficha(source, base_path, "instrumental", prompt=request.prompt,
                         seed=track.seed, seed_origin=track.seed_origin,
                         seed_requested=request.seed,
                         effective_parameters=job.get("effective_parameters"),
                         provenance=job.get("provenance"))
            if target_bpm is None:
                # Sin BPM objetivo no hay nada que verificar ni que reintentar:
                # la base se medirá de todos modos al cuadrar la voz.
                measured, measure_error, obeys = None, None, None
            else:
                measured, measure_error = await _measure_base_tempo(base_path)
                obeys = _tempo_obeys(
                    measured, target_bpm, settings.remix.tempo_verify_tolerance_bpm)
            normalized = octave = None
            if measured and target_bpm is not None:
                try:
                    raw_bpm = float(measured["bpm"])
                    normalized = nearest_octave_bpm(raw_bpm, target_bpm)
                    if abs(normalized - raw_bpm) > 1e-9:
                        octave = "double" if normalized > raw_bpm else "half"
                except (KeyError, TypeError, ValueError):
                    normalized = octave = None
            entries.append({
                "file": base_path.name, "seed": track.seed,
                "bpm": None if measured is None else measured.get("bpm"),
                "confidence": None if measured is None else measured.get("confidence"),
                "bpm_normalized": None if octave is None else round(normalized, 2),
                "octave": octave,
                "error": measure_error, "obeys": obeys,
            })
            if obeys is True:
                if octave:
                    factor = "×2" if octave == "double" else "÷2"
                    step(f"Base medida: {float(measured['bpm']):.2f} bpm "
                         f"({factor} = {normalized:.2f}). Cumple el tempo pedido.")
                else:
                    step(f"Base medida: {float(measured['bpm']):.2f} bpm. Cumple el tempo pedido.")
            elif obeys is False:
                detail = (f"{float(measured['bpm']):.2f} bpm" if measured
                          else f"sin pulso medible ({measure_error})")
                step(f"Base medida: {detail}; se pidió {target_bpm}. No cumple.")
            attempt_take.append((base_path, track, measured, obeys))
        job["vocal_base_tempo"]["attempts"].append({
            "attempt": draw + 1, "seed": generation.seed, "tracks": entries})
        take, state, again = _select_tempo_attempt(
            attempt_take, draw + 1, attempts, target_bpm)
        if state is not None:
            job["vocal_base_tempo"]["selected"] = state
        if not again:
            if state == "last_marked":
                step(f"Tras {attempts} intento(s) ninguna base obedeció a {target_bpm} bpm; "
                     "se publica la última con su medida real y su aviso.")
            break
        step(f"Reintento {draw + 2}/{attempts}: el motor no obedeció al BPM pedido.")
    saved: list[str] = []
    metadata: list[dict] = []
    for index, (base_path, track, _base_measure, _obeys) in enumerate(take):
        suffix = "" if len(take) == 1 else f"-v{index + 1}"
        step(f"Cuadrando tu voz sobre la base {index + 1}/{len(take)}…")
        mixed, info = await _mezclar_voz_en_base(
            base_path, vocals_path, groove,
            f"{stem}-con-voz{suffix}", step, key_info,
        )
        if info.get("key_match") is False and not info.get("transpose_semitones"):
            job.setdefault("warnings", []).append(
                f"Variante {index + 1}: la base está en "
                f"{(info.get('base_key') or {}).get('key', 'tonalidad desconocida')} y la "
                f"fuente en {(info.get('source_key') or {}).get('key', 'tonalidad desconocida')}; "
                "no se transpone por límite y la mezcla queda marcada."
            )
        if info.get("tempo_match") is False:
            job.setdefault("warnings", []).append(
                f"Variante {index + 1}: el tempo de la base no coincide con la fuente "
                f"(tolerancia ±{settings.remix.tempo_verify_tolerance_bpm:g} BPM); queda marcada."
            )
        job["peak_gain_db"] = info.get("peak_gain_db")
        job["target_true_peak_dbtp"] = info.get("target_true_peak_dbtp")
        _throw_if_cancelled(job)
        # [M3] Tempo de la mezcla final (voz + base): el que importa al oírla.
        measured = await asyncio.to_thread(_measure_bpm, mixed)
        # La marca sobrevive en la ficha: BIBLIOTECA la enseña aunque se
        # recargue la app; `None` significa «no medible», no «coincide».
        coherence = {
            "key_match": info.get("key_match"),
            "tempo_match": info.get("tempo_match"),
            "tempo_octave": info.get("tempo_octave"),
            "transpose_semitones": info.get("transpose_semitones"),
            "harmonically_aligned": info.get("harmonically_aligned"),
            "base_key": (info.get("base_key") or {}).get("key"),
            "source_key": (info.get("source_key") or {}).get("key"),
            "base_bpm_measured": (info.get("base_groove") or {}).get("bpm"),
        }
        if cover_stretch is not None:
            coherence["cover_source_stretch"] = cover_stretch
        _carry_ficha(source, mixed, "remix", prompt=request.prompt, seed=track.seed,
                     seed_origin=track.seed_origin, effective_parameters=job.get("effective_parameters"),
                     seed_requested=request.seed, provenance=job.get("provenance"),
                     peak_gain_db=info.get("peak_gain_db"),
                     target_true_peak_dbtp=info.get("target_true_peak_dbtp"),
                     published_true_peak_dbtp=(info.get("loudness") or {}).get("input_tp"),
                     coherence=coherence,
                     **(measured or {}))
        saved.append(mixed.name)
        metadata.append({"file_name": mixed.name, "seed": track.seed,
                         "seed_origin": track.seed_origin, "alignment": info})
    job["elapsed_seconds"] = round(time.monotonic() - started, 1)
    loudness = await asyncio.to_thread(measure_loudness, settings.outputs_dir / saved[0])
    step(f"Listo: {len(saved)} mezcla(s) con tu voz en BIBLIOTECA.")
    job.update(
        status="succeeded",
        phase="Listo",
        result={
            "mix": saved[0],
            "variants": saved,
            "vocals": vocals_path.name,
            "with_vocals": True,
            "mode": "voz",
            "metadata": metadata,
        },
        loudness=loudness,
    )


async def _run_ai_remix(
    job_id: str, source: Path, request: AiRemixRequest, groove: dict, stem: str
) -> None:
    """Ejecuta el remix con IA paso a paso (stem → base IA → mezcla)."""
    job = remix_jobs[job_id]
    started = time.monotonic()

    def step(text: str) -> None:
        _throw_if_cancelled(job)
        job["phase"] = text
        job["events"].append({"t": round(time.monotonic() - started, 1), "text": text})
        del job["events"][:-30]
        job["elapsed_seconds"] = round(time.monotonic() - started, 1)
        logger.info(f"[remix {job_id[:8]}] {text}")

    if job.get("cancelled"):
        logger.info(f"Remix {job_id[:8]} ya cancelado antes de arrancar: no se toca nada")
        return

    job["compute_active"] = True
    try:
        gen = settings.generation
        guidance_remix = gen.guidance_by_model.get(gen.remix_model, gen.guidance_scale)
        steps_remix = gen.steps_by_model.get(gen.remix_model, gen.inference_steps)
        step(
            f"Modelo del motor: {gen.remix_model} (guidance {guidance_remix:g}, "
            f"{steps_remix} pasos: el prompt pesa más que en el turbo)."
        )
        def on_update(status: Any) -> None:
            _throw_if_cancelled(job)
            prev = job.get("engine_phase") or ""
            job["engine_progress"] = status.progress
            ratio = status.moving_progress()
            # Si el motor no da moving_progress (None o congelado en 0.8),
            # intentar extraer progreso real de progress_text (ej. "Sampling 12/50").
            if ratio is None or ratio >= 1.0:
                text = (status.progress_text or status.stage or "").strip()
                m = re.search(r'(\d+)\s*/\s*(\d+)', text)
                if m:
                    try:
                        n, d = int(m.group(1)), int(m.group(2))
                        if d > 0 and 0 < n <= d:
                            ratio = n / d
                    except (ValueError, ZeroDivisionError):
                        pass
            job["progress_ratio"] = ratio
            text = (status.progress_text or status.stage or "").strip()
            job["engine_phase"] = text
            # La UI pinta `phase`. Un corte del sondeo no puede dejarla en Error.
            job["phase"] = _human_phase(status.status, text, status.stage)
            job["status"] = "running"
            job["elapsed_seconds"] = round(time.monotonic() - started, 1)
            if text and text != prev:
                job["events"].append({"t": job["elapsed_seconds"], "text": text})
                del job["events"][:-30]

        # Modo conservar-voz (spec/02 [R5]): tu voz se separa y la música
        # es nueva; la fuerza no aplica y la letra no se usa.
        if request.mode == "voz":
            await _modo_conservar_voz(
                job_id, job, source, request, groove, stem, step, on_update
            )
            return

        # Cover nativo (spec/02 [R2]): el motor OYE la pista y la reviste
        # del estilo pedido, conservando la estructura (música-guía del
        # modelo: la UI «Remix» es una operación cover). Fuerza manual manda;
        # en auto la deduce el prompt (doc: 0,3-0,5 cambios grandes,
        # 0,7-0,9 sutiles).
        if request.cover_strength is None:
            strength = settings.generation.remix_cover_strength
            step(f"Fuerza configurada {strength:g}.")
        else:
            strength = float(request.cover_strength)
            step(f"Fuerza manual {strength:g} (0 = otro tema, 1 = casi el mismo).")
        letra = (request.lyrics or "").strip()
        if request.instrumental is True:
            step("Instrumental solicitado explícitamente.")
        elif letra:
            step("La versión canta tu letra nueva con el estilo pedido.")
        else:
            step("Sin letra nueva: no se añade una orden de eliminar la voz; cover puede resintetizarla.")
        if request.duration_seconds:
            step(f"Duración pedida: {float(request.duration_seconds):g} s (si no, la del tema).")
        if request.bpm:
            step(f"Tempo pedido: {float(request.bpm):g} bpm (si no, el del tema).")
        step(f"Reestilando «{source.name}»: el motor oye tu pista, no una base nueva…")
        generation = await asyncio.to_thread(_prepare_ai_generation, request, source, groove)
        job["effective_parameters"] = music.build_payload(generation)
        job["engine_active"] = True
        try:
            task_id, _ = await music.submit(generation)
            job["engine_task_id"] = task_id
            _save_history()
            final = await music.wait(task_id, on_update=on_update)
        finally:
            job["engine_active"] = False
        _throw_if_cancelled(job)
        if not final.succeeded:
            raise MusicEngineError(final.error or "El motor terminó con error")
        # Batch 2 (spec/02 [R3]): el motor devuelve hasta 2 variantes; se
        # guardan TODAS y el usuario elige en BIBLIOTECA. Sin batch, una sola.
        tracks = [item for item in final.tracks if item.file]
        if not tracks:
            raise MusicEngineError("El motor no devolvió audio")
        step(f"Descargando {len(tracks)} variante(s)…")
        saved: list[str] = []
        metadata: list[dict] = []
        for index, track in enumerate(tracks):
            name = stem if len(tracks) == 1 else f"{stem}-v{index + 1}"
            out_path = _unique_output_path(_safe_name(name, DEFAULT_STEM), ".mp3")
            await music.download(track.file, out_path)
            # [M3] El tempo del cover se mide en el MP3 nuevo (el del origen
            # no sirve si el reestilo cambió el ritmo).
            measured = await asyncio.to_thread(_measure_bpm, out_path)
            _carry_ficha(source, out_path, "remix", prompt=request.prompt, seed=track.seed,
                         seed_origin=track.seed_origin, effective_parameters=job.get("effective_parameters"),
                         seed_requested=request.seed, provenance=job.get("provenance"),
                         **(measured or {}))
            saved.append(out_path.name)
            metadata.append({"file_name": out_path.name, "seed": track.seed, "seed_origin": track.seed_origin})
        loudness = await asyncio.to_thread(measure_loudness, settings.outputs_dir / saved[0])
        step(f"Reestilo listo: {len(saved)} variante(s) en BIBLIOTECA.")
        job.update(
            status="succeeded",
            phase="Listo",
            result={
                "mix": saved[0],
                "variants": saved,
                "with_vocals": False if request.instrumental is True else True if letra else None,
                "vocal_intent": "instrumental" if request.instrumental is True else "new_lyrics" if letra else "source",
                "cover_strength": strength,
                "metadata": metadata,
            },
            loudness=loudness,
        )
    except Exception as exc:  # noqa: BLE001
        if job.get("cancelled"):
            job.update(status="failed", phase="Cancelado", error=CANCELLED_MESSAGE,
                       elapsed_seconds=round(time.monotonic() - started, 1))
        else:
            logger.error(f"Remix IA falló ({job_id}): {exc}")
            job.update(status="failed", phase="Error", error=str(exc),
                       elapsed_seconds=round(time.monotonic() - started, 1))
    finally:
        # El modo voz retorna tras mezclar. Su resultado terminal también
        # debe sobrevivir al reinicio, junto con errores y cancelaciones.
        job["compute_active"] = False
        _save_history()


@app.get("/audio/remix/ai/{job_id}")
async def audio_remix_ai_status(job_id: str) -> dict[str, Any]:
    """Progreso real del remix con IA (pasos, eventos y resultado)."""
    job = remix_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Ese remix no existe")
    return _public_side_job(job)


def _separator_estado() -> tuple[bool, str]:
    """(¿disponible?, dispositivo) con subprocesos reales: demucs importa
    torch (segundos) y `pick_device` llama a nvidia-smi. NUNCA en el hilo del
    evento: ahí congelaría TODA la API (bug 2026-10-08)."""
    return separator_available(), pick_device()


@app.get("/audio/separate/status")
async def audio_separate_status() -> dict[str, Any]:
    """¿Está el motor de separación instalado? (la UI lo dice, no lo inventa)

    El trabajo es bloqueante y va en un hilo (`asyncio.to_thread`): en el
    hilo del evento congelaba la API entera ~5 s y en CREAR el AÑADIR se
    quedaba en «SIN DATOS DEL MOTOR». Además el estado se cachea en
    `separator_service.is_available` (positivo para siempre, negativo 60 s:
    un chequeo fallido no deja la separación muerta toda la sesión).
    """
    disponible, dispositivo = await asyncio.to_thread(_separator_estado)
    return {
        "available": disponible,
        "device": dispositivo,
        "message": (
            "Separación de voces disponible."
            if disponible
            else "Separación no instalada: sigue usándose el mezclado normal."
        ),
    }


separate_jobs: dict[str, dict[str, Any]] = {}

daw_export_jobs: dict[str, dict[str, Any]] = {}

_GPU_ACTIVE = {"queued", "running"}


def _gpu_busy() -> str | None:
    """En 8 GB solo cabe un trabajo pesado. El segundo espera."""
    if active_analysis():
        return "El audio original se está analizando. Espera a que termine antes de remezclar."
    if any(job.get("status") in _GPU_ACTIVE or job.get("compute_active") for job in jobs.values()):
        return "Hay una generación en la GPU. Espera a que termine: en 8 GB no caben dos a la vez."
    if any(job.get("status") in _GPU_ACTIVE or job.get("compute_active") for job in remix_jobs.values()):
        return "Hay un remix con IA en curso. Espera a que termine antes de usar la GPU."
    if any(job.get("status") in _GPU_ACTIVE or job.get("compute_active") for job in separate_jobs.values()):
        return "Hay una separación en curso. demucs y el motor no caben juntos en 8 GB."
    if any(job.get("status") in _GPU_ACTIVE or job.get("compute_active") for job in daw_export_jobs.values()):
        return "Hay una exportación DAW en curso. Espera a que termine."
    return None


async def _run_separate(job_id: str, source: Path, stem: str) -> None:
    """demucs en un hilo: la API sigue respondiendo mientras separa."""
    job = separate_jobs[job_id]
    if job.get("cancelled"):
        logger.info(f"Separación {job_id[:8]} ya cancelada antes de arrancar: no se toca nada")
        return
    job["status"] = "running"
    job["compute_active"] = True
    _push_event(job, "Separando la voz")
    # Nombres libres reservados antes de separar: una segunda separación del
    # mismo tema numera en vez de pisar la anterior (spec E1, nunca se pisa).
    targets: dict[str, Path] = {}
    try:
        targets = {
            "voces": _unique_output_path(f"{stem}-voces", ".mp3"),
            "base": _unique_output_path(f"{stem}-base", ".mp3"),
        }
        result = await asyncio.to_thread(
            SeparatorService.separate, source, settings.outputs_dir, stem,
            lambda: bool(job.get("cancelled")), settings.remix, targets,
        )
        _throw_if_cancelled(job)
        _carry_ficha(source, settings.outputs_dir / result["vocals"], "vocals")
        _carry_ficha(source, settings.outputs_dir / result["base"], "instrumental")
        _push_event(job, "Voces y base listas")
        job.update(
            status="succeeded",
            phase="Lista",
            device=result["device"],
            vocals=result["vocals"],
            base=result["base"],
        )
    except Exception as exc:  # noqa: BLE001
        job["elapsed_seconds"] = _live_elapsed(job)
        # Lo que este trabajo escribiera a medias no se publica.
        for path in targets.values():
            path.unlink(missing_ok=True)
            _ficha_path(path).unlink(missing_ok=True)
        if job.get("cancelled"):
            job.update(status="failed", phase="Cancelado", error=CANCELLED_MESSAGE)
        else:
            logger.error(f"Separación {job_id} falló: {exc}")
            job.update(status="failed", phase="Error", error=str(exc))
    job["compute_active"] = False
    _save_history()


@app.post("/audio/separate")
async def audio_separate(request: SeparateRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
    """Arranca la extracción de voz y base. El trabajo sigue en GET /audio/separate/{job_id}."""
    if (busy := _gpu_busy()):
        raise HTTPException(status_code=409, detail=busy)
    source = _find_audio(request.file_name, request.source_kind)
    stem = _safe_name(
        request.output_name or Path(request.file_name).stem, "separacion"
    )
    stem = Path(stem).stem
    job_id = uuid.uuid4().hex
    _remember(separate_jobs, job_id, {
        "job_id": job_id,
        "status": "queued",
        "phase": "En cola",
        "source": source.name,
        "prompt": source.name,
        "error": None,
        "events": [],
        "started": time.monotonic(),
        "created_at": _now(),
    })
    _push_event(separate_jobs[job_id], "En cola")
    background_tasks.add_task(_run_separate, job_id, source, _safe_name(stem, "separacion"))
    return {"job_id": job_id, "status": "queued"}


@app.get("/audio/separate/{job_id}")
async def audio_separate_status_job(job_id: str) -> dict[str, Any]:
    job = separate_jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Esa separación no existe")
    return _public_side_job(job)


class DawExportRequest(BaseModel):
    file_name: str
    source_kind: Literal["output", "upload"] = "output"
    output_name: str | None = None


@app.get("/audio/export-daw/status")
async def audio_export_daw_status() -> dict[str, Any]:
    from daw_export_service import is_available
    ok, msg = is_available(settings)
    return {"available": ok, "message": msg}


async def _run_daw_export(job_id: str, source: Path, stem: str) -> None:
    from daw_export_service import export_daw
    job = daw_export_jobs[job_id]
    if job.get("cancelled"):
        return
    job["status"] = "running"
    job["compute_active"] = True
    _push_event(job, "Preparando exportación DAW")
    try:
        ficha = _load_ficha(source)
        result = await asyncio.to_thread(
            export_daw, source, settings.outputs_dir, stem, settings, ficha,
            lambda: bool(job.get("cancelled")),
            lambda msg: (_push_event(job, msg), job.update(phase=msg)),
        )
        _throw_if_cancelled(job)
        zip_name = result["zip_name"]
        job["output_name"] = zip_name
        job["result"] = {"zip": zip_name, **result}
        job.update(status="succeeded", phase="Lista", error=None)
        _push_event(job, "Paquete DAW listo")
    except Exception as exc:  # noqa: BLE001
        job["elapsed_seconds"] = _live_elapsed(job)
        if job.get("cancelled"):
            job.update(status="failed", phase="Cancelado", error=CANCELLED_MESSAGE)
        else:
            logger.error(f"Exportación DAW {job_id} falló: {exc}")
            job.update(status="failed", phase="Error", error=str(exc))
    job["compute_active"] = False
    _save_history()


@app.post("/audio/export-daw")
async def audio_export_daw(request: DawExportRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
    if (busy := _gpu_busy()):
        raise HTTPException(status_code=409, detail=busy)
    source = _find_audio(request.file_name, request.source_kind)
    stem = _safe_name(request.output_name or Path(request.file_name).stem, "daw-export")
    stem = Path(stem).stem
    job_id = uuid.uuid4().hex
    _remember(daw_export_jobs, job_id, {
        "job_id": job_id,
        "status": "queued",
        "phase": "En cola",
        "source": source.name,
        "prompt": source.name,
        "error": None,
        "events": [],
        "started": time.monotonic(),
        "created_at": _now(),
    })
    _push_event(daw_export_jobs[job_id], "En cola")
    background_tasks.add_task(_run_daw_export, job_id, source, stem)
    return {"job_id": job_id, "status": "queued"}


@app.get("/audio/export-daw/{job_id}")
async def audio_export_daw_job(job_id: str) -> dict[str, Any]:
    job = daw_export_jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Esa exportación no existe")
    return _public_side_job(job)


@app.get("/music/config")
async def music_config() -> dict[str, Any]:
    """Valores por defecto y límites del motor, para que el frontend no los invente."""
    return asdict(settings.generation)


@app.get("/music/models")
async def music_models() -> dict[str, Any]:
    """Qué modelo está permitido en esta GPU y cuáles ve el motor.

    No cambia el modelo. Cargar otro descargaría el turbo y, con el XL o el
    base, puede no caber en 8 GB.
    """
    if engine_lifecycle.active:
        state = engine_lifecycle.state
        if state != "awake":
            return _idle_model_status(state)
        async with engine_lifecycle.operation():
            if engine_lifecycle.state != "awake":
                return _idle_model_status(engine_lifecycle.state)
            return await _read_engine_models()
    return await _read_engine_models()


def _idle_model_status(state: str) -> dict[str, Any]:
    idle = state == "idle"
    return {
        "configured": settings.generation.model,
        "allowed": list(settings.generation.allowed_models),
        "remix_model": settings.generation.remix_model,
        "loaded": None,
        "loaded_lm": None,
        "available": [],
        "vram_free_mb": None,
        "error": engine_lifecycle.error,
        "idle": idle,
        "lifecycle_state": state,
        "note": (
            "El motor está en reposo; la siguiente operación lo iniciará."
            if idle else "El motor está cambiando de estado."
        ),
    }


async def _read_engine_models() -> dict[str, Any]:
    configured = settings.generation.model
    allowed = list(settings.generation.allowed_models)
    available: list[str] = []
    loaded = None
    lm_loaded = None
    error = None
    try:
        info = await music.engine_info()
        loaded = info.get("loaded_model")
        lm_loaded = info.get("loaded_lm_model")
        data = await music.list_models()
        rows: list[Any] = []
        if isinstance(data, dict) and isinstance(data.get("models"), list):
            rows = data["models"]
        elif isinstance(data, dict) and isinstance(data.get("data"), list):
            rows = data["data"]
        elif isinstance(data, list):
            rows = data
        for item in rows:
            if not isinstance(item, dict):
                continue
            ident = str(item.get("id") or item.get("name") or "")
            short = ident.split("/")[-1].strip()
            if short and short not in available:
                available.append(short)
    except (MusicEngineError, Exception) as exc:  # noqa: BLE001 - el listado no debe tumbar el panel
        error = str(exc)
    return {
        "configured": configured,
        "allowed": allowed,
        "remix_model": settings.generation.remix_model,
        "loaded": loaded,
        "loaded_lm": lm_loaded,
        "available": available,
        "vram_free_mb": await asyncio.to_thread(free_vram_mb),
        "error": error,
        "note": (
            "En 8 GB cabe un modelo cada vez: el motor cambia entre turbo y remix "
            "al vuelo. El XL y el base no se cargan desde aquí."
        ),
    }


def _prepare_generation(request: MusicGenRequest) -> tuple[GenerationRequest, dict]:
    """Única preparación antes de reservar un job y antes del envío."""
    try:
        prompt = style_for_engine(request.prompt, settings)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    generation = GenerationRequest(
        prompt=prompt, constraint_prompt=style_caption(request.prompt),
        lyrics=request.lyrics, instrumental=request.instrumental,
        duration_seconds=request.duration_seconds, bpm=request.bpm, key_scale=request.key_scale,
        time_signature=request.time_signature, language=request.language,
        inference_steps=request.inference_steps, guidance_scale=request.guidance_scale,
        seed=request.seed, batch_size=request.batch_size, audio_format=request.audio_format,
        model=request.model, task_type=request.task_type,
        source_path=str(_find_audio(request.source_name, request.source_kind)) if request.source_name else None,
        repaint_start=request.repaint_start, repaint_end=request.repaint_end,
        cover_strength=request.cover_strength, use_format=request.use_format,
    )
    try:
        prepared = music.preview(generation)
    except MusicEngineError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return generation, prepared


class StyleEnglishRequest(BaseModel):
    prompt: str = ""


@app.post("/music/style-english")
async def style_english(body: StyleEnglishRequest) -> dict[str, str]:
    """El mismo inglés que el envío. La letra no entra en esta ruta."""
    try:
        prompt = await asyncio.to_thread(style_for_engine, body.prompt, settings)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"prompt": prompt}


@app.post("/music/preview")
async def generation_preview(request: MusicGenRequest) -> dict[str, Any]:
    _generation, prepared = await asyncio.to_thread(_prepare_generation, request)
    return prepared


@app.post("/music/generate")
async def generate_music(
    request: MusicGenRequest, background_tasks: BackgroundTasks
) -> dict[str, Any]:
    """Envía la generación al motor local y sigue el resultado en segundo plano."""
    async with _ADMIT_GENERATION:
        generation, prepared = await asyncio.to_thread(_prepare_generation, request)
        if (busy := _gpu_busy()):
            raise HTTPException(status_code=409, detail=busy)
        job_id = uuid.uuid4().hex
        audio_format = request.audio_format or settings.generation.audio_format
        # Tarea y modelo efectivos: VERSIÓN/TRAMO (cover/repaint) van al modelo de
        # remix si no se pide otro. El mismo criterio aplica build_payload.
        task = request.task_type or settings.generation.task_type
        model = settings.generation.model_for(task, request.model)
        # Nombre elegido por el usuario; si no, "pista-sin-nombre" numerado (spec E1).
        suffix = f".{audio_format}"
        stem = _safe_name(request.output_name, DEFAULT_STEM)
        output_name = _unique_output_path(stem, suffix).name
        # La traducción ya cedió el bucle. La reserva queda antes del siguiente await.
        job = {
            "job_id": job_id, "status": "queued", "engine_status": 0,
            "prompt": request.prompt,
            "instrumental": (settings.generation.instrumental if task == "text2music" and request.instrumental is None
                             else request.instrumental),
            "output_name": output_name, "lyrics": request.lyrics, "bpm": request.bpm,
            "key_scale": request.key_scale, "time_signature": request.time_signature,
            "model": model, "task_type": task, "source_name": request.source_name,
            "seed": request.seed, "created_at": _now(), "started": time.monotonic(),
            "progress": "", "progress_ratio": 0.0, "stage": "queued",
            "phase": "Comprobando el motor local", "elapsed_seconds": 0.0,
            "events": [], "duration_seconds": None, "error": None,
            "effective_parameters": prepared["effective_parameters"],
            "provenance": prepared["provenance"], "warnings": prepared["warnings"],
            "compute_active": True, "engine_active": False,
        }
        _remember(jobs, job_id, job)
        _save_history()
    try:
        await engine_lifecycle.ensure_awake()
        health = await music.health()
        if not health.get("reachable"):
            raise HTTPException(
                status_code=503,
                detail="El motor de música no está activo. Ejecuta scripts\\open_musicia.ps1 o deja los servicios activos.",
            )
        _throw_if_cancelled(job)
        # El contrato común conserva el texto completo del usuario.
        job.update(status="running", phase="Enviando al motor local")
        job["engine_active"] = True
        task_id, initial_status = await music.submit(generation)
        _throw_if_cancelled(job)
    except HTTPException as exc:
        job.update(status="failed", phase="Error", error=str(exc.detail), completed_at=_now())
        job.update(compute_active=False, engine_active=False)
        _save_history()
        raise
    except Exception as exc:
        logger.error(f"No se pudo enviar la generación al motor: {exc}")
        job.update(status="failed", phase="Cancelado" if job.get("cancelled") else "Error",
                   error=CANCELLED_MESSAGE if job.get("cancelled") else str(exc), completed_at=_now())
        job.update(compute_active=False, engine_active=False)
        _save_history()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    job.update(engine_task_id=task_id, status="queued", phase="Enviada al motor local")
    background_tasks.add_task(_finalize_generation, job_id)

    return {
        "status": initial_status,
        "job_id": job_id,
        "engine_task_id": task_id,
        "status_url": f"/music/status/{job_id}",
    }


@app.get("/music/status/{job_id}")
async def music_status(job_id: str) -> dict[str, Any]:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Generación no encontrada")
    payload = dict(job)
    if job["status"] in {"succeeded"}:
        payload["audio_url"] = f"/music/audio/{job['output_name']}"
    return payload


def _live_elapsed(job: dict[str, Any]) -> float:
    """Segundos desde el arranque si el trabajo sigue. Si no, el valor guardado."""
    started = job.get("started")
    if isinstance(started, (int, float)) and job.get("status") in _GPU_ACTIVE:
        return round(time.monotonic() - started, 1)
    return float(job.get("elapsed_seconds") or 0.0)


def _push_event(job: dict[str, Any], text: str) -> None:
    """Anota fase y evento con el reloj real. La UI enseña los últimos."""
    job["phase"] = text
    elapsed = _live_elapsed(job)
    job["elapsed_seconds"] = elapsed
    events = job.setdefault("events", [])
    events.append({"t": elapsed, "text": text})
    del events[:-30]


def _remember(store: dict[str, Any], job_id: str, job: dict[str, Any]) -> None:
    """Guarda un job podando historial viejo: los activos no se tocan nunca,
    de los terminados se quedan los últimos `job_history` (config, 30).
    Sin esto los tres diccionarios crecen sin límite en sesiones largas y
    /music/jobs (sondeado cada 3 s) engorda en cada respuesta."""
    store[job_id] = job
    cap = settings.job_history
    terminal = [jid for jid, j in store.items() if j.get("status") not in _GPU_ACTIVE]
    if len(terminal) > cap:
        for jid in sorted(terminal, key=lambda j: store[j].get("created_at") or "")[: len(terminal) - cap]:
            del store[jid]


CANCELLED_MESSAGE = "Cancelado por el usuario"

# Historial en disco (spec/02 [Q1]): la API olvida al reiniciar; el fichero
# no. Estado de ejecución, no biblioteca: fuera de outputs/ y con gitignore.
HISTORY_FILE = BACKEND_DIR / "job_history.json"

# Campos que sobreviven al reinicio por familia (solo lo que la UI enseña;
# nada de handles ni tiempos monotonicos, que no valen tras arrancar).
_MUSIC_KEPT = (
    "job_id", "status", "phase", "prompt", "instrumental", "output_name",
    "lyrics", "bpm", "key_scale", "time_signature", "model", "task_type",
    "source_name", "seed", "created_at", "completed_at", "elapsed_seconds",
    "duration_seconds", "error", "effective_parameters", "provenance", "warnings", "variants", "variant_metadata",
)
_REMIX_KEPT = (
    "job_id", "status", "phase", "source", "source_dir", "prompt", "output_name", "base_bpm",
    "created_at", "completed_at", "elapsed_seconds", "result", "error", "project",
    "source_digest", "effective_parameters", "engine_task_id", "preserved_groups", "duration_seconds", "source_analysis",
    "provenance", "warnings", "operations", "pending_material",
    "steps", "stop_requested", "sequence_partial", "sequence_stopped_at",
)
_SEPARATE_KEPT = (
    "job_id", "status", "phase", "source", "prompt", "device", "vocals",
    "base", "created_at", "completed_at", "elapsed_seconds", "error", "result", "source_digest", "source_kind",
)


def _job_uses_motor(job: dict[str, Any], store: str) -> bool:
    """Indica si cancelar este trabajo dependerá de la lease ACE-Step activa."""
    if store in {"music", "remix"} and "engine_active" in job:
        return job.get("status") in _GPU_ACTIVE and bool(job.get("engine_active"))
    if job.get("status") != "running" or store == "separate":
        return False
    return not (store == "remix" and str(job.get("phase") or "").startswith("Separando"))


def _throw_if_cancelled(job: dict[str, Any]) -> None:
    """Aborta el runner si el usuario lo paró: la excepción la recoge el
    except del runner y deja failed/Cancelado (nunca pisa con otro estado)."""
    if job.get("cancelled"):
        raise MusicEngineError(CANCELLED_MESSAGE)


def _snapshot_job(kept: tuple[str, ...], job: dict[str, Any]) -> dict[str, Any]:
    snap = {key: job.get(key) for key in kept}
    snap["events"] = list((job.get("events") or [])[-5:])
    snap["restored"] = True
    return snap


def _save_history() -> None:
    """Foto del historial en disco: se llama al terminar cada trabajo y al
    cancelar. Escritura atómica (tmp + replace) para no dejar medio fichero."""
    try:
        data = {
            "music": [_snapshot_job(_MUSIC_KEPT, j) for j in jobs.values()],
            "remix": [_snapshot_job(_REMIX_KEPT, j) for j in remix_jobs.values()],
            "separate": [_snapshot_job(_SEPARATE_KEPT, j) for j in separate_jobs.values()],
            "daw_export": [_snapshot_job(_SEPARATE_KEPT, j) for j in daw_export_jobs.values()],
        }
        tmp = HISTORY_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, HISTORY_FILE)
    except OSError as exc:
        logger.warning(f"No se pudo guardar el historial de trabajos: {exc}")


def _load_history() -> None:
    """Al arrancar: recupera el historial y marca interrumpidos los que
    quedaron activos (el motor perdió su tarea al caer la API)."""
    try:
        raw = HISTORY_FILE.read_text(encoding="utf-8")
    except OSError:
        return
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        logger.warning(f"Historial ilegible, se empieza vacío: {exc}")
        return
    if not isinstance(data, dict):
        return
    for key, store in (("music", jobs), ("remix", remix_jobs), ("separate", separate_jobs), ("daw_export", daw_export_jobs)):
        rows = data.get(key)
        if not isinstance(rows, list):
            continue
        for item in rows:
            if not isinstance(item, dict) or not item.get("job_id"):
                continue
            item.setdefault("events", [])
            if item.get("status") in _GPU_ACTIVE:
                item["status"] = "failed"
                item["phase"] = "Interrumpido"
                item["error"] = "Interrumpido: la API se reinició antes de terminar"
                item["completed_at"] = _now()
            _remember(store, item["job_id"], item)
    logger.info(f"Historial recuperado de {HISTORY_FILE.name}")


def _painted_ratio(job: dict[str, Any]) -> float | None:
    """None si el número guardado no es un avance. No se repone desde el motor."""
    if "progress_ratio" in job and job["progress_ratio"] is None:
        return None
    ratio = job.get("progress_ratio")
    if ratio is None:
        ratio = job.get("engine_progress") or 0.0
    try:
        return float(ratio or 0.0)
    except (TypeError, ValueError):
        return None


def _public_side_job(job: dict[str, Any]) -> dict[str, Any]:
    """El sondeo ve el mismo reloj y el mismo porcentaje que la cola."""
    view = dict(job)
    view["elapsed_seconds"] = _live_elapsed(job)
    view["progress_ratio"] = _painted_ratio(job)
    view["events"] = list((job.get("events") or [])[-5:])
    return view


def _side_job_view(job: dict[str, Any]) -> dict[str, Any]:
    """Remix IA y separación, en la misma cola que las generaciones."""
    result = job.get("result") if isinstance(job.get("result"), dict) else {}
    output_name = result.get("mix") or result.get("base") or job.get("output_name") or job.get("base")
    status = job.get("status")
    return {
        "job_id": job["job_id"],
        "status": status,
        "prompt": job.get("prompt") or job.get("source") or "",
        "progress": "",
        "progress_ratio": _painted_ratio(job),
        "stage": job.get("source") or "",
        "phase": job.get("phase") or "",
        "elapsed_seconds": _live_elapsed(job),
        "events": (job.get("events") or [])[-5:],
        "steps": job.get("steps"),
        "engine_progress_text": job.get("engine_progress_text") or "",
        "output_name": output_name,
        "duration_seconds": None,
        "error": job.get("error"),
        "created_at": job.get("created_at"),
        "audio_url": f"/music/audio/{output_name}" if status == "succeeded" and output_name else None,
    }


def _job_view(job: dict[str, Any]) -> dict[str, Any]:
    """Vista de un job para la cola: progreso humano y tiempos incluidos."""
    return {
        "job_id": job["job_id"],
        "status": job["status"],
        "prompt": job.get("prompt", ""),
        "progress": job.get("progress", ""),
        "progress_ratio": _painted_ratio(job),
        "stage": job.get("stage", ""),
        "phase": job.get("phase", ""),
        "elapsed_seconds": job.get("elapsed_seconds", 0.0),
        "events": job.get("events", [])[-5:],
        "output_name": job.get("output_name"),
        "duration_seconds": job.get("duration_seconds"),
        "error": job.get("error"),
        "created_at": job.get("created_at"),
        "audio_url": f"/music/audio/{job['output_name']}" if job["status"] == "succeeded" else None,
    }


@app.get("/music/jobs")
async def music_jobs() -> dict[str, Any]:
    """Cola de trabajos de esta sesión: activos y últimos terminados.

    La UI la consulta para mostrar el panel de trabajos; si se cierra la
    ventana, los jobs siguen aquí (mientras la API viva).
    """
    order = {"running": 0, "queued": 1, "succeeded": 2, "failed": 3}
    views = [_job_view(j) for j in jobs.values()]
    views.extend(_side_job_view(j) for j in remix_jobs.values())
    views.extend(_side_job_view(j) for j in separate_jobs.values())
    views.extend(_side_job_view(j) for j in daw_export_jobs.values())
    items = sorted(
        views,
        key=lambda j: (order.get(j["status"], 4), j.get("created_at") or ""),
    )
    return {"items": items, "library_version": _library_version(),
            "uploads_version": _audio_list_version(_uploads_dir(), set(settings.uploads.allowed_suffixes))}


@app.get("/music/process-logs")
async def process_logs() -> dict[str, Any]:
    """Final real de la salida del motor, de su error y del error de la API."""
    try:
        streams = await asyncio.to_thread(collect_process_logs, settings.process_logs, PROJECT_ROOT)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"streams": streams}


def _audio_list_version(directory: Path, suffixes: set[str]) -> str:
    """Huella de nombres y metadata: detecta cambios también en pistas antiguas."""
    entries = []
    try:
        paths = list(directory.iterdir())
    except OSError:
        paths = []
    for path in paths:
        if path.suffix.lower() not in suffixes:
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        if path.is_file():
            entries.append((path.name, stat.st_size, stat.st_mtime_ns))
    return hashlib.sha256(json.dumps(sorted(entries), ensure_ascii=False).encode("utf-8")).hexdigest()


def _library_version() -> str:
    """Mismo listado MP3 que BIBLIOTECA, incluyendo borrados y renombrados."""
    return _audio_list_version(settings.outputs_dir, {".mp3"})


@app.post("/music/jobs/{job_id}/cancel")
async def cancel_job(job_id: str) -> dict[str, Any]:
    """Para un trabajo en curso (spec/02 [Q2]): se suelta sin descargar nada.
    El motor no ofrece cancelación de tarea; la lease detiene el proceso
    propio cuando la operación cancelada deja de sondear y no hay otra activa."""
    for store_name, store in (("music", jobs), ("remix", remix_jobs), ("separate", separate_jobs), ("daw_export", daw_export_jobs)):
        if job_id in store:
            job = store[job_id]
            break
    else:
        raise HTTPException(status_code=404, detail="Ese trabajo no existe")
    if job.get("status") not in _GPU_ACTIVE:
        raise HTTPException(status_code=409, detail="El trabajo ya terminó")
    engine_was_active = _job_uses_motor(job, store_name)
    job["cancelled"] = True
    note = (
        "El motor se detendrá al cerrar la operación activa."
        if engine_was_active else "No había una tarea ACE-Step activa."
    )
    error = CANCELLED_MESSAGE
    job.update(status="failed", phase="Cancelado", error=error, completed_at=_now())
    _save_history()
    logger.info(f"Trabajo {job_id[:8]} cancelado ({store_name}){': ' + note if note else ''}")
    return {"status": "cancelled", "job_id": job_id, "note": note or CANCELLED_MESSAGE}


@app.get("/music/audio/{name}")
async def music_audio(name: str) -> FileResponse:
    path = _resolve_output(name)
    # Solo audio: las fichas (.ficha.json) viven en el mismo directorio y no
    # deben salir por la ruta de audio.
    if path.suffix.lower() not in settings.paths.audio_suffixes:
        raise HTTPException(status_code=404, detail="Ese fichero no es un audio")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Audio no generado todavía")
    # MIME por extensión (hoy todo es mp3; si un día hay wav no mentirá).
    media_type, _ = mimetypes.guess_type(path.name)
    return FileResponse(path, media_type=media_type or "audio/mpeg", filename=path.name)


@app.get("/music/library")
async def music_library() -> dict[str, Any]:
    """Lista los MP3 reales del directorio de salidas (biblioteca local)."""
    outputs = settings.outputs_dir
    zips = sorted(outputs.glob("*-daw*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    items = []
    for path in sorted(outputs.glob("*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True):
        stat = path.stat()
        ficha = _read_ficha(path)
        stem = path.stem
        daw_zip = next((z.name for z in zips if z.stem == f"{stem}-daw" or z.stem.startswith(f"{stem}-daw-") or z.name.startswith(f"{stem}-daw")), None)
        items.append(
            {
                "name": path.name,
                "size_bytes": stat.st_size,
                "modified": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                "bpm": None if ficha is None else ficha.get("bpm"),
                # [M3] Tempo real medido al terminar; None si no se midió
                # (pista antigua o medición fallida): la UI no enseña nada.
                "bpm_measured": None if ficha is None else ficha.get("bpm_measured"),
                "bpm_confidence": None if ficha is None else ficha.get("bpm_confidence"),
                # Equivalencia de octava ya decidida al medir (None si no aplica).
                "bpm_normalized": None if ficha is None else ficha.get("bpm_normalized"),
                "octave": None if ficha is None else ficha.get("octave"),
                "key_scale": None if ficha is None else ficha.get("key_scale"),
                "lyrics": None if ficha is None else ficha.get("lyrics"),
                "model": None if ficha is None else ficha.get("model"),
                "task_type": None if ficha is None else ficha.get("task_type"),
                "prompt": None if ficha is None else ficha.get("prompt"),
                # Pico real del MP3 publicado y atenuación aplicada por el guard:
                # None en pistas antiguas o sin medición (la UI no enseña nada).
                "published_true_peak_dbtp": None if ficha is None else ficha.get("published_true_peak_dbtp"),
                "peak_gain_db": None if ficha is None else ficha.get("peak_gain_db"),
                # Marca de coherencia tonal/rítmica del modo voz (None en
                # pistas sin ella): la UI la enseña, no la inventa.
                "coherence": None if ficha is None else ficha.get("coherence"),
                "daw_zip": daw_zip,
            }
        )
    return {"outputs_dir": str(outputs), "items": items}


# ---------------------------------------------------------------------------
# Subida y remix de audio del usuario
# ---------------------------------------------------------------------------

UPLOADS_SUBDIR = "uploads"


def _uploads_dir() -> Path:
    d = settings.outputs_dir / UPLOADS_SUBDIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _resolve_upload(name: str) -> Path:
    candidate = (_uploads_dir() / Path(name).name).resolve()
    uploads = _uploads_dir().resolve()
    # Comparación insensible a mayúsculas (Windows) y robusta a unresolved paths
    if not str(candidate).lower().startswith(str(uploads).lower() + os.sep):
        raise HTTPException(status_code=400, detail="Nombre de fichero no válido")
    return candidate


@app.post("/audio/upload")
async def audio_upload(file: UploadFile, quantize: bool = False) -> dict[str, Any]:
    """Guarda un MP3/WAV real en outputs/uploads/ y lo analiza (DSP puro).

    Devuelve features + hipótesis (música/voz/mixta) para que la UI
    pregunte al usuario qué quiere hacer. Nunca se asume nada.
    """
    limits = settings.uploads
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in limits.allowed_suffixes:
        raise HTTPException(
            status_code=400,
            detail=f"Solo se aceptan ficheros {', '.join(limits.allowed_suffixes)}",
        )
    # Tope en MB legible a partir de la configuración, no de un literal.
    max_mb = limits.max_bytes // (1024 * 1024)
    # Si el cliente declara el tamaño, se rechaza sin leer nada.
    declared = getattr(file, "size", None)
    if declared is not None and declared > limits.max_bytes:
        raise HTTPException(status_code=413, detail=f"El fichero supera los {max_mb} MB")

    stem = Path(file.filename).stem
    safe = _safe_name(stem, "upload", suffix=suffix)
    target = _uploads_dir() / f"{uuid.uuid4().hex[:8]}-{safe}"
    written = 0
    try:
        # A trozos: un cuerpo enorme se corta al llegar al tope, sin cargarlo
        # entero en memoria (el límite tiene que actuar ANTES, no después).
        with target.open("wb") as handle:
            while chunk := await file.read(limits.chunk_bytes):
                written += len(chunk)
                if written > limits.max_bytes:
                    raise HTTPException(status_code=413, detail=f"El fichero supera los {max_mb} MB")
                handle.write(chunk)
        if written == 0:
            raise HTTPException(status_code=400, detail="Fichero vacío")
    except BaseException:
        target.unlink(missing_ok=True)
        raise

    try:
        analysis = await asyncio.to_thread(analyze_audio, target)
    except (ValueError, FileNotFoundError) as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - fichero corrupto/no decodificable
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Audio no decodificable: {exc}") from exc

    quantized_name = None
    bpm_measured = None
    bpm_target = settings.remix.quantize_target_bpm
    if quantize and bpm_target and bpm_target > 0:
        try:
            groove = await asyncio.to_thread(detect_groove, target)
            bpm_measured = groove.get("bpm")
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"No se pudo medir el BPM para cuantizar {target.name}: {exc}")
            bpm_measured = None
        if bpm_measured and bpm_measured > 0:
            ratio = bpm_target / bpm_measured
            if ratio < 1 / settings.remix.quantize_max_ratio or ratio > settings.remix.quantize_max_ratio:
                logger.warning(f"Estiramiento fuera de limite para {target.name}: {ratio:.3f}; no se cuantiza")
                bpm_measured = None
            else:
                try:
                    quantized = target.with_name(f"{target.stem}-q{target.suffix}")
                    await asyncio.to_thread(MixerService.tempo_audio, target, quantized, ratio,
                                            analysis["duration_seconds"], settings.remix)
                    quantized_name = quantized.name
                    logger.info(f"Cuantizado {target.name}: {bpm_measured:g} -> {bpm_target:g} bpm ({ratio:.3f})")
                except Exception as exc:  # noqa: BLE001
                    logger.warning(f"No se pudo cuantizar {target.name}: {exc}")
                    quantized_name = None
    logger.info(f"Subida analizada: {target.name} ({analysis['duration_seconds']}s)")
    return {"status": "success", "file_name": target.name, "analysis": analysis,
            "quantized_file": quantized_name, "bpm_measured": bpm_measured,
            "bpm_target": (bpm_target if (quantize and quantized_name) else None)}


@app.get("/audio/uploads")
async def list_uploads() -> dict[str, Any]:
    """Lista los audios subidos (MP3 y WAV)."""
    items = []
    for path in sorted(_uploads_dir().iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if path.suffix.lower() in settings.uploads.allowed_suffixes:
            stat = path.stat()
            items.append(
                {
                    "name": path.name,
                    "size_bytes": stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                }
            )
    return {"dir": str(_uploads_dir()), "items": items}


@app.get("/audio/uploads/file/{name}")
async def upload_file(name: str) -> FileResponse:
    """Sirve un audio subido para reproducirlo/descargarlo."""
    path = _resolve_upload(name)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Audio no encontrado")
    media = "audio/wav" if path.suffix.lower() == ".wav" else "audio/mpeg"
    return FileResponse(path, media_type=media, filename=path.name)


@app.delete("/audio/uploads/{name}")
async def delete_upload(name: str) -> dict[str, Any]:
    path = _resolve_upload(name)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Audio no encontrado")
    path.unlink()
    _drop_ficha(path)
    logger.info(f"Subida borrada: {path.name}")
    return {"status": "deleted", "name": path.name}


@app.get("/music/style_options")
async def music_style_options(prompt: str = "") -> dict[str, Any]:
    """Chips y capas detectadas de un prompt (datos de prompt_style, sin LM).

    La UI pinta lo que este catálogo dice: chips sugeridos según el género
    detectado y marca activos los detalles ya escritos. Determinista y
    barato: se puede pedir en cada pulsación.
    """
    return analyze_prompt(prompt)


@app.get("/music/genre_glossary")
def music_genre_glossary(q: str = "", limit: int = 50) -> dict[str, Any]:
    """Glosario real de estilos: vocabulario del motor (único, 1.3.97).

    `genres_vocab.txt` es la whitelist con la que el motor restringe el campo
    genres: lo que no está ahí, el modelo no puede escribirlo. Es el glosario
    de estilos y subestilos tal y como los entiende él (vocabulario técnico
    del modelo ACE-Step), no una lista propia ni curada de géneros 'entendidos'
    según la documentación del modelo.

    Metadatos añadidos:
    - source: archivo de vocabulario del modelo.
    - entry_count: número total de entradas contadas en el vocabulario.
    - purpose: propósito del vocabulario (whitelist de constrained logits para el
      campo `genres` en el metadata estructurado del modelo).

    Advertencia: el endpoint devuelve líneas literales del archivo del modelo;
    no incluye géneros que el modelo 'entienda' según su guía de usuario, solo
    lo que técnicamente puede emitir para el campo structured genres.
    """
    result = glossary_search(q, limit=limit)
    result["source"] = str(VOCAB_PATH)
    result["entry_count"] = glossary_entry_count()
    result["purpose"] = "Constrained logits whitelist for genres field metadata in ACE-Step"
    return result


@app.get("/music/genre_glossary/combine")
def music_genre_glossary_combine(a: str = "", b: str = "", limit: int = 50) -> dict[str, Any]:
    """Combinaciones de dos estilos que existen en el vocabulario del modelo.

    Ejemplo real: techno + hardcore devuelve «hardcore techno». Si la mezcla
    no está en el archivo, la lista sale vacía (nunca se inventa una forma).
    """
    return glossary_combine(a, b, limit=limit)


@app.post("/music/enhance_prompt")
async def music_enhance_prompt(request: EnhancePromptRequest) -> dict[str, Any]:
    """Prepara selecciones explícitas y detalles con procedencia (B9b/R10)."""
    try:
        options = {"bpm": request.bpm, "main_style": request.main_style,
                   "influence_styles": request.influence_styles,
                   "include_descriptions": request.include_descriptions,
                   "exclusion_source": request.exclusion_source}
        # Validar el original antes de traducir. Los detalles se traducen solos:
        # mezclar primero prosa inglesa y restricciones ES pierde negaciones.
        prepared = enhance_prompt(request.prompt, **options)
        # La exclusión viaja al motor en inglés aunque no haya estilo elegido:
        # si el modelo no entiende «sin bombo», no puede honorarlo.
        if request.prompt.strip() and (request.main_style or known_exclusion_spans(request.prompt)):
            details = await asyncio.to_thread(translate_style_details, request.prompt)
            prepared = enhance_prompt(request.prompt, details_for_engine=details, **options)
            for warning in translation_warnings(request.prompt, details):
                if warning not in prepared["warnings"]:
                    prepared["warnings"].append(warning)
        return prepared
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/audio/remix_prompt")
async def audio_remix_prompt(request: RemixPromptRequest) -> dict[str, Any]:
    """Sugiere un prompt para remixar/re-crear un audio, desde su análisis DSP real.

    Re-analiza el fichero (análisis puro, rápido) y compone un prompt base
    según el tipo confirmado por el usuario; lo enriquece con las reglas de
    producción. Devuelve el prompt y en qué se basa (transparencia).
    """
    source = _find_audio(request.file_name, request.source_kind)

    try:
        a = analyze_audio(source)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    kind = request.kind if request.kind in REMIX_BASES else "musica"
    parts = [REMIX_BASES[kind]]
    if a.get("bpm"):
        parts.append(f"{a['bpm']} bpm")
    parts.append(REMIX_BASS_STRONG if a.get("bass_ratio", 0) >= 0.55 else REMIX_BASS_BALANCED)
    parts.append(REMIX_DYN_STEADY if a.get("dynamics_std_db", 0) < 9 else REMIX_DYN_EXPRESSIVE)
    if a.get("silence_ratio", 0) >= 0.15:
        parts.append(REMIX_PAUSES)

    try:
        enhanced = enhance_prompt(", ".join(parts), bpm=a.get("bpm"))
        prompt = enhanced["enhanced"]
        additions = enhanced["additions"]
    except ValueError:
        prompt = ", ".join(parts)
        additions = []

    return {
        "prompt": prompt,
        "additions": additions,
        "basis": {
            "bpm": a.get("bpm"),
            "bass_ratio": a.get("bass_ratio"),
            "dynamics_std_db": a.get("dynamics_std_db"),
            "duration_seconds": a.get("duration_seconds"),
            "kind": kind,
        },
    }


@app.get("/audio/peaks/{name}")
def audio_peaks(
    name: str, buckets: int = 400, source_kind: str | None = None
) -> dict[str, Any]:
    """Picós de amplitud para pintar la forma de onda en el editor visual.

    Devuelve `buckets` valores 0..1 (máx por intervalo), Python puro.
    `source_kind` (upload | output) desambigua homónimos igual que el resto:
    esa lista manda y la otra solo es reserva.
    """
    if not 50 <= buckets <= 2000:
        raise HTTPException(status_code=400, detail="buckets debe estar entre 50 y 2000")

    from audio_analysis import ANALYSIS_RATE
    from pydub import AudioSegment
    import math

    source = _find_audio(name, source_kind)

    try:
        with source.open("rb") as stream:
            audio = AudioSegment.from_file(stream, format=source.suffix.lstrip("."))
        audio = (
            audio.set_channels(1)
            .set_frame_rate(ANALYSIS_RATE)
            .set_sample_width(2)
        )
        samples = list(audio.get_array_of_samples())
        if not samples:
            raise ValueError("Audio sin muestras")
        size = max(1, len(samples) // buckets)
        peaks = []
        for i in range(buckets):
            chunk = samples[i * size:(i + 1) * size]
            if chunk:
                peaks.append(min(1.0, max(abs(min(chunk)), abs(max(chunk))) / 32768.0))
            else:
                peaks.append(0.0)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.error(f"Picós falló: {exc}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "name": source.name,
        "duration_seconds": round(len(audio) / 1000.0, 2),
        "buckets": len(peaks),
        "peaks": [round(p, 4) for p in peaks],
    }


def _retuned(audio, frame_rate: int):
    """El mismo PCM reinterpretado a otro frame rate (efecto de cinta).

    Usa el constructor público de AudioSegment, no `_spawn` (privado y
    susceptible a romperse al actualizar pydub).
    """
    from pydub import AudioSegment

    return AudioSegment(data=audio.raw_data, sample_width=audio.sample_width,
                        frame_rate=frame_rate, channels=audio.channels)


def _render_remix_dsp(source: Path, output_path: Path, request: RemixRequest) -> float:
    """Aplica recorte, reverse, pitch, tempo, fundidos y gain con pydub.

    Devuelve la duración del MP3 resultante en segundos. Corre en un hilo
    aparte para no bloquear el bucle de la API.
    """
    from pydub import AudioSegment

    with source.open("rb") as stream:
        audio = AudioSegment.from_file(stream, format=source.suffix.lstrip("."))

    start_ms = max(0, int(request.trim_start_s * 1000))
    end_ms = len(audio) if request.trim_end_s is None else int(request.trim_end_s * 1000)
    if start_ms >= len(audio) or end_ms <= start_ms:
        raise ValueError("Recorte vacío: revisa inicio y fin")
    audio = audio[max(0, start_ms):min(end_ms, len(audio))]

    if request.reverse:
        audio = audio.reverse()
    # La frecuencia de salida es la configurada (remix.sample_rate), no un
    # 44100 fijo: un remuestreo extra degradaba la calidad sin motivo.
    output_rate = settings.remix.sample_rate
    if request.pitch_semitones != 0:
        # Pitch por resample (efecto de velocidad de cinta; clásico en remix)
        new_rate = int(audio.frame_rate * (2.0 ** (request.pitch_semitones / 12.0)))
        audio = _retuned(audio, new_rate).set_frame_rate(output_rate)
    if request.tempo != 1.0:
        # Tempo = cambiar velocidad de reproducción (compone con el pitch aquí)
        new_rate = int(audio.frame_rate * request.tempo)
        audio = _retuned(audio, new_rate).set_frame_rate(output_rate)
    if request.fade_in_ms > 0:
        audio = audio.fade_in(int(request.fade_in_ms))
    if request.fade_out_ms > 0:
        audio = audio.fade_out(int(request.fade_out_ms))
    if request.gain_db != 0.0:
        audio = audio + request.gain_db

    output_path.parent.mkdir(parents=True, exist_ok=True)
    audio.export(output_path, format="mp3").close()
    return round(len(audio) / 1000.0, 2)


@app.post("/audio/remix")
async def audio_remix(request: RemixRequest) -> dict[str, Any]:
    """Remix DSP real: tempo (speed), pitch (resample), reverse, gain, fades, recorte.

    Acepta audio de outputs/ (biblioteca) o de uploads/ (subidas), como mix y peaks.
    El DSP corre fuera del bucle de la API y las escrituras del mismo stem
    se serializan para que salidas y fichas no colisionen.
    """
    # Busca en la lista que dice la UI (source_kind); sin ella, outputs primero.
    source = _find_audio(request.file_name, request.source_kind)

    if not PROC_MIN_TEMPO <= request.tempo <= PROC_MAX_TEMPO:
        raise HTTPException(status_code=400, detail=f"tempo debe estar entre {PROC_MIN_TEMPO:g} y {PROC_MAX_TEMPO:g}")
    if not -PROC_MAX_PITCH <= request.pitch_semitones <= PROC_MAX_PITCH:
        raise HTTPException(status_code=400, detail=f"pitch_semitones debe estar entre -{PROC_MAX_PITCH:g} y +{PROC_MAX_PITCH:g}")
    if not PROC_MIN_GAIN_DB <= request.gain_db <= PROC_MAX_GAIN_DB:
        raise HTTPException(status_code=400, detail=f"gain_db fuera de rango ({PROC_MIN_GAIN_DB:g} a +{PROC_MAX_GAIN_DB:g})")
    if not 0 <= request.fade_in_ms <= PROC_MAX_FADE_MS:
        raise HTTPException(status_code=400, detail=f"fade_in_ms fuera de rango (0-{PROC_MAX_FADE_MS:g})")
    if not 0 <= request.fade_out_ms <= PROC_MAX_FADE_MS:
        raise HTTPException(status_code=400, detail=f"fade_out_ms fuera de rango (0-{PROC_MAX_FADE_MS:g})")

    output_name = request.output_name
    stem = _safe_name(output_name, DEFAULT_STEM) if output_name else _derive_stem(request.file_name, "remix")
    async with await _dsp_write_lock(stem):
        output_path = _unique_output_path(stem, ".mp3")
        try:
            duration_seconds = await asyncio.to_thread(_render_remix_dsp, source, output_path, request)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:  # noqa: BLE001
            logger.error(f"Remix falló: {exc}")
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    _carry_ficha(source, output_path, "remix")
    logger.info(f"Remix OK: {output_path.name} ({duration_seconds}s)")
    return {
        "status": "success",
        "file_name": output_path.name,
        "duration_seconds": duration_seconds,
    }


@app.delete("/music/audio/{name}")
async def delete_audio(name: str) -> dict[str, Any]:
    """Borra un MP3 real del directorio de salidas."""
    path = _resolve_output(name)
    try:
        path.unlink()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Audio no encontrado") from exc
    except PermissionError as exc:
        if getattr(exc, "winerror", None) in (32, 33):
            detail = f"No se puede borrar «{path.name}»: otro proceso utiliza el archivo. {exc}"
            status_code = 409
        else:
            detail = f"No se puede borrar «{path.name}»: acceso denegado. {exc}"
            status_code = 403
        logger.warning(detail)
        raise HTTPException(status_code=status_code, detail=detail) from exc
    except OSError as exc:
        detail = f"No se pudo borrar «{path.name}»: {exc}"
        logger.error(detail)
        raise HTTPException(status_code=500, detail=detail) from exc
    try:
        _drop_ficha(path)
    except OSError as exc:
        detail = f"Audio «{path.name}» borrado, pero no se pudo borrar su ficha: {exc}"
        logger.error(detail)
        raise HTTPException(status_code=500, detail=detail) from exc
    logger.info(f"Audio borrado: {path.name}")
    return {"status": "deleted", "name": path.name}


@app.post("/music/audio/delete_many")
async def delete_many_audio(request: DeleteManyRequest) -> dict[str, Any]:
    """Borra un bloque de MP3 de la biblioteca en una sola petición (spec/02 [L2]).

    Reutiliza el borrado individual. Ausentes, ocupados y errores reales
    se reportan por separado, sin impedir borrar el resto del bloque.
    """
    deleted: list[str] = []
    not_found: list[str] = []
    blocked: list[str] = []
    failed: list[dict[str, Any]] = []
    for name in request.names:
        try:
            result = await delete_audio(name)
        except HTTPException as exc:
            if exc.status_code == 404:
                not_found.append(name)
            elif exc.status_code == 409:
                blocked.append(name)
            else:
                failed.append({"name": name, "detail": exc.detail, "status_code": exc.status_code})
            continue
        deleted.append(result["name"])
    logger.info(
        f"Bloque borrado: {len(deleted)} ok, {len(not_found)} no encontrados, "
        f"{len(blocked)} ocupados, {len(failed)} errores"
    )
    return {
        "status": "partial" if blocked or failed else "deleted",
        "deleted": deleted, "not_found": not_found, "blocked": blocked, "failed": failed,
    }


@app.post("/audio/process")
async def audio_process(request: AudioProcessRequest) -> dict[str, Any]:
    """Post-proceso real (gain/fade/recorte) de un audio de outputs/ con pydub."""
    source = _resolve_output(request.file_name)
    if not source.exists():
        raise HTTPException(status_code=404, detail="Audio de origen no encontrado")

    stem = _safe_name(request.output_name, DEFAULT_STEM) if request.output_name else _derive_stem(request.file_name, "edit")

    if not PROC_MIN_GAIN_DB <= request.gain_db <= PROC_MAX_GAIN_DB:
        raise HTTPException(status_code=400, detail=f"gain_db fuera de rango ({PROC_MIN_GAIN_DB:g} a +{PROC_MAX_GAIN_DB:g})")
    if not 0 <= request.fade_in_ms <= PROC_MAX_FADE_MS:
        raise HTTPException(status_code=400, detail=f"fade_in_ms fuera de rango (0-{PROC_MAX_FADE_MS:g})")
    if not 0 <= request.fade_out_ms <= PROC_MAX_FADE_MS:
        raise HTTPException(status_code=400, detail=f"fade_out_ms fuera de rango (0-{PROC_MAX_FADE_MS:g})")

    async with await _dsp_write_lock(stem):
        output_path = _unique_output_path(stem, ".mp3")
        try:
            duration_ms = await asyncio.to_thread(
                process_audio,
                source=source,
                output=output_path,
                gain_db=request.gain_db,
                fade_in_ms=request.fade_in_ms,
                fade_out_ms=request.fade_out_ms,
                trim_start_s=request.trim_start_s,
                trim_end_s=request.trim_end_s,
            )
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:  # noqa: BLE001
            logger.error(f"Post-proceso falló: {exc}")
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    _carry_ficha(source, output_path, "edit")
    logger.info(f"Post-proceso OK: {output_path.name} ({duration_ms / 1000:.1f}s)")
    return {
        "status": "success",
        "file_name": output_path.name,
        "duration_seconds": round(duration_ms / 1000.0, 2),
    }


@app.post("/music/write_lyrics")
async def music_write_lyrics(request: WriteLyricsRequest) -> dict[str, Any]:
    """Letra automática desde el LM local del motor (híbrido: el usuario edita).

    Delega en `/format_input` del motor solo si el campo está vacío. Con
    frases del usuario no se llama: el LM las sustituye por otro texto y,
    mientras genera, `/health` deja de contestar y la pastilla pasa a APAGADO.
    """
    escritas = request.lyrics.strip()
    if escritas:
        logger.info("write_lyrics: frases del usuario, sin LM")
        return {
            "lyrics": escritas,
            "source": "tus_frases",
            "caption": request.prompt,
            "bpm": None,
            "key_scale": None,
            "time_signature": None,
            "vocal_language": request.language,
            "warning": (
                "Tus frases se conservan tal como las escribiste; "
                "el motor no las reestructura ni añade partes de canción."
            ),
        }

    await engine_lifecycle.ensure_awake()
    health = await music.health()
    if not health.get("reachable"):
        raise HTTPException(
            status_code=503,
            detail=(
                "El motor de música no está activo. Abre Musicia.exe y vuelve a intentarlo."
            ),
        )
    try:
        result = await music.write_lyrics(
            caption=request.prompt,
            lyrics=request.lyrics,
            language=request.language,
            duration_seconds=request.duration_seconds,
            bpm=request.bpm,
            key_scale=request.key_scale,
        )
    except Exception as exc:  # noqa: BLE001
        # El LM puede no estar listo (arranque en frío). Si el usuario escribió
        # frases, nunca fallamos: se construye la canción con ellas.
        logger.warning(f"write_lyrics: motor no disponible ({exc})")
        if request.lyrics.strip():
            return {
                "lyrics": request.lyrics.strip(),
                "source": "tus_frases",
                "caption": request.prompt,
                "bpm": None,
                "key_scale": None,
                "time_signature": None,
                "vocal_language": request.language,
                "warning": (
                    "El motor de letras todavía no estaba listo; tus frases se "
                    "conservan tal como las escribiste. Pulsa GENERAR cuando quieras."
                ),
            }
        raise HTTPException(
            status_code=503,
            detail=(
                "El motor de letras no está listo todavía (arrancando). "
                "Escribe dos frases y pulsa otra vez ESCRIBIRLA POR MÍ."
            ),
        ) from exc

    lyrics_text = str(result.get("lyrics") or "")
    if not lyrics_text.strip():
        raise HTTPException(
            status_code=502,
            detail="El motor no devolvió letra. Escribe la tuya: el campo está editable.",
        )

    # El LM local (0.6B) a menudo devuelve solo estructura instrumental o
    # degenera en texto repetido. No lo disimulamos: si el usuario ya escribió
    # algo, se devuelve SU texto (la app lo estructura); si no, se avisa.
    outside_brackets = re.sub(r"\[[^\]]*\]", " ", lyrics_text)
    words = re.findall(r"[^\W\d_]{2,}", outside_brackets, flags=re.UNICODE)
    instrumental_only = "instrumental" in lyrics_text.lower() and len(words) < 12

    # ¿Ha aportado algo nuevo sobre lo que escribió el usuario?
    user_words = {
        w.lower() for w in re.findall(r"[^\W\d_]{3,}", request.lyrics, flags=re.UNICODE)
    }
    new_words = {w.lower() for w in words} - user_words

    # ¿Es texto degenerado (una línea repetida en bucle)?
    lines = [l.strip() for l in lyrics_text.splitlines() if l.strip()]
    repetition = 0.0
    if lines:
        counts: dict[str, int] = {}
        for line in lines:
            counts[line] = counts.get(line, 0) + 1
        repetition = max(counts.values()) / len(lines)
    degenerate = repetition >= 0.4 and len(lines) >= 4

    useless = instrumental_only or degenerate or (request.lyrics.strip() and len(new_words) < 8)
    warning = None
    source = "modelo"
    if useless:
        warning = (
            "El LM local no ha compuesto letra. Escribe dos frases y pulsa "
            "otra vez ESCRIBIRLA POR MÍ: la canción se construye con ellas."
        )
        if request.lyrics.strip():
            # Nunca se tira lo que escribió el usuario: se devuelve su texto
            # y se dice de dónde sale (antes se etiquetaba «modelo» igual).
            lyrics_text = request.lyrics.strip()
            source = "tus_frases"
        else:
            source = "modelo_descartado"

    bpm = result.get("bpm")
    if not isinstance(bpm, (int, float)) or not 40 <= bpm <= 220:
        bpm = None  # el LM a veces propone 300 bpm: se descarta

    return {
        "lyrics": lyrics_text,
        "source": source,
        "caption": result.get("caption"),
        "bpm": bpm,
        "key_scale": result.get("key_scale"),
        "time_signature": result.get("time_signature"),
        "vocal_language": result.get("vocal_language") or request.language,
        "warning": warning,
    }


@app.patch("/music/audio/{name}")
async def rename_audio(name: str, request: RenameRequest) -> dict[str, Any]:
    """Renombra un audio de outputs/ o uploads/ (spec E1), sin pisar otros.

    El nombre se sanea con `_safe_name` y si ya existe se numera: nombre,
    (2), (3)… Renombrar en línea no rompe referencias porque las URLs viajan
    siempre por nombre, nunca por ruta.
    """
    source = _find_audio(name, request.source_kind)
    stem = _safe_name(request.new_name, DEFAULT_STEM)
    # Desambigua dentro del MISMO directorio donde vive el fichero.
    suffix = source.suffix or ".mp3"
    target = source.with_name(f"{stem}{suffix}")
    index = 2
    while target.exists() and target != source:
        if index > settings.generation.max_name_versions:
            raise HTTPException(status_code=409, detail="Demasiadas versiones con ese nombre")
        target = source.with_name(f"{_versioned_stem(stem, index)}{suffix}")
        index += 1
    if target == source:
        return {"status": "unchanged", "name": source.name}
    source.rename(target)
    _move_ficha(source, target)
    logger.info(f"Audio renombrado: {source.name} -> {target.name}")
    return {"status": "renamed", "name": target.name, "renamed_from": source.name}


# ---------------------------------------------------------------------------
# UI de escritorio: la API sirve el build del frontend para Electron.
# El monta se hace al final para no tapar las rutas de la API.
# ---------------------------------------------------------------------------

_DIST = PROJECT_ROOT / "frontend" / "dist"
_remix_runtime = RemixProjectRuntime(
    app, music, settings, remix_jobs, separate_jobs, _find_audio, _gpu_busy,
    _remember, _public_side_job, _push_event, _save_history, _unique_output_path,
    _safe_name, _carry_ficha, _measure_bpm, _now, _throw_if_cancelled,
    lifecycle=engine_lifecycle, measure_key=_measure_project_key,
)
register_source_understanding(app, music, settings, _find_audio, _gpu_busy,
                              lifecycle=engine_lifecycle)
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(_DIST), html=True), name="ui")
    logger.info(f"UI de escritorio servida desde {_DIST}")
else:
    logger.warning(f"Sin UI: falta el build del frontend en {_DIST} (npm run build)")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.host, port=settings.port)
