# Project knowledge

Proyecto Musicia: creación musical con IA en local (FastAPI + React/Vite + Electron).

## Quickstart
- Setup backend: `pip install -r backend/requirements.txt` (requiere ffmpeg en PATH para pydub)
- Setup frontend: `cd frontend && npm install`
- Setup motor de música: `cd vendor/ACE-Step-1.5 && uv sync` (Python 3.11+, torch cu128, ~10 GB de pesos en la 1ª ejecución)
- App de escritorio (Electron): `powershell -ExecutionPolicy Bypass -File scripts/open_musicia.ps1` (motor + API + ventana)
- Arranque de servicios solo: `powershell -ExecutionPolicy Bypass -File scripts/start_local.ps1`
- Parar: `powershell -ExecutionPolicy Bypass -File scripts/stop_local.ps1`
- Prueba de humo real: `powershell -ExecutionPolicy Bypass -File scripts/verify_e2e.ps1 -Seconds 30` (genera música y verifica el MP3 con ffprobe)
- Dev backend: `backend/venv/Scripts/python.exe backend/main.py`
- Dev frontend (HMR en navegador solo para desarrollar): `cd frontend && npm run dev`
- La UI en producción la sirve la propia API en `/` (mount de `frontend/dist`); hay que hacer `npm run build` tras cambiar el frontend
- Tests: `backend/test_*.py` (unittest) y `frontend/src/*.test.js` (Node; `npm test` dentro de `frontend/`). Suite vigente (2026-12-17): backend 659 tests (656 PASS/3 omitidos), frontend 130/130, lint/build verdes. Evidencia histórica detallada en `memory.md`.

## Architecture
- `backend/` — FastAPI: generación ACE-Step 1.5, voz cantada por el mismo motor, mezcla ffmpeg (atempo/loudnorm), separación demucs, DSP y análisis con pydub.
  - Perfil vigente: SFT en toda la app; 50 pasos, guidance 9, batch 2, LM 0.6B, thinking/use_format off (config efectiva, no defaults de UI).
  - `remix_project.py`: original/referencia, cover/repaint/grupos y trazabilidad; `source_understanding.py`: análisis local revisable de la fuente.
- `frontend/` — React 19 + Vite + Tailwind + Tone.js; Electron (`frontend/main.cjs`, CommonJS; contextIsolation + sandbox). En producción Electron carga `http://127.0.0.1:8000`; en dev sin build, `http://localhost:5173`.
- `spec/` — requisitos/arquitectura/pendientes del producto (`00`-`03`, `05`-`06` históricos/plan). `memory.md` es la bitácora.
- `scripts/` — arranque/parada y humo e2e. `vendor/ACE-Step-1.5/` — motor externo.

## Metodología (TDD ligero local)

- El usuario es el orquestador: preguntar antes de decisiones no triviales.
- Para cambio no trivial: plan corto + aprobación antes de codificar.
- Flujo: test rojo (o prueba que falle) -> cambio mínimo -> verde -> refactor con tests verdes.
- Evidencia real obligatoria: tests/lint/build/prueba ejecutada; registrar en `memory.md`.
- Sin orquestación externa innecesaria; trabajar local-first para ahorrar tokens.

## Conventions
- VRAM: turbo y SFT ejecutados en GPU 8 GB; perfil vigente SFT, tier3/tier4 con offload. Mediciones históricas no acreditan margen actual. `acestep-v15-base` instalado/opción en UI, no perfil vigente; XL/SFT-stems no instalados.
- Si una generación falla: el error real viaja en `job["error"]` y en `logs/acestep-api.err.log`; nunca se maquilla.
- REGLAS INNEGOCIABLES:
  - NO HARDCODE: valores en config/parámetros, nunca mágicos en código.
  - NO STUB: todo código se ejecuta de verdad; cero placeholders ni éxitos falsos.
  - NO FAKE: verificación con ejecución real (archivo existe, duración > 0, código de salida 0).
  - LOCAL-FIRST: generación en la máquina del usuario; dependencias de red se declaran en memory.md.
  - BITÁCORA: cada decisión/prueba se anota en memory.md con fecha.
- Formato/linting: ESLint 9 flat config (`frontend/eslint.config.js`); Tailwind utility-first con tokens en `frontend/src/index.css`.
- Versión y entrega (regla 2026-11-13): cada cambio de producto se anota en `memory.md`, sube `version` en `frontend/package.json`, se reconstruye `frontend/dist` (`npm run build`) y se recompila `Musicia.exe` (`scripts/build_launcher.ps1`); nunca entregar EXE con versión anterior.
- Patterns: especificaciones de canción como datos (JSON), servicios backend como clases estáticas con loguru.
- Evitar: endpoints mock, datos inventados, constantes mágicas, servicios en la nube sin declarar en la bitácora.
