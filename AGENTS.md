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
- Tests: `backend/test_*.py` (unittest) y `frontend/src/*.test.js` (Node; `npm test` dentro de `frontend/`). **Suite vigente 2026-12-16**: backend **659 tests (656 PASS/3 omitidos)** y frontend **129/129**, con lint/build verdes; prueba GPU real de la base por prompt con una sola mezcla a -1,54 dBTP y otra de 342 s con cuadre por octava a -1,34 dBTP. Auditoría técnica 2026-11-11 validada en el alcance ejecutado: 466 backend (464 PASS/2 omitidos), frontend 77/77, lint/build verdes, APPROVE de 11 correcciones y 20 fuentes coincidentes (cifra **histórica**, conservada como referencia fechada). Evidencia en `logs/audit-ui-20261111/`: UI functional-05 21 pasos, recovery-03 cinco pasos, Crear GPU con dos MP3 de 20 s, cancelación StrictMode, identidad API/cold/parada y SALIR real. Tester independiente PASS y reviewer APPROVE constan en sus informes finales; esos resultados no cierran R9/R10/B6/B7/Q2/R18 integrales ni certifican escucha artística. Formularios/previews no equivalen a nueva generación GPU individual de cover/repaint/voz/grupos-transform; matriz y deudas T9–T12 en spec/02/03. El FAIL previo de 457 pruebas se conserva como incidencia de cleanup de fixture sin causa definitiva, sin relajar el predicado productivo; la suite final y focal posteriores están verdes

## Architecture
- `backend/` — FastAPI: generación ACE-Step 1.5, voz cantada por el mismo motor (la locución edge-tts se quitó el 2026-10-05), mezcla ffmpeg (atempo/loudnorm), separación demucs, DSP y análisis con pydub
  - Perfil aprobado: SFT en toda la app desde el 2026-10-09; 50 pasos, guidance 9, batch 2, LM 0.6B, thinking/use_format off (valores/config efectivos, no defaults inventados por UI)
  - `remix_project.py`: original/referencia, cover/repaint/grupos y trazabilidad; `source_understanding.py`: análisis local revisable de la fuente. Los cuatro grupos reales son voz, batería, bajo y acompañamiento restante; no stems individuales supuestos
- `frontend/` — React 19 + Vite + Tailwind + Tone.js; app de escritorio via Electron (`frontend/main.cjs`, CommonJS porque el package.json es `"type": "module"`; contextIsolation + sandbox)
  - En producción Electron carga `http://127.0.0.1:8000` (la API sirve la UI); en dev sin build, carga `http://localhost:5173`
- `.agents/` — definiciones de agentes (music-orchestrator, music-composer, audio-engineer)
- `spec/` — especificación SDD: principios (00), arquitectura (01), requisitos (02), pendientes (03), ejército de agentes (04)
  - `spec/05-MEJORAS.md` es histórico; `spec/06-REMIX-INTEGRAL.md` contiene el plan R9 autorizado. Auditoría CI reabrió el cierre R9/R10; CII autoriza sus correcciones. No reactivar decisiones antiguas ni declarar que solo falta oído sin completar los criterios técnicos
- Agentes SDD GLOBALES en `~/.agents/`: `sd-coordinator` (pregunta antes de decidir), `sd-editor` (implementa), `sd-tester` (verifica con evidencia), `sd-reviewer` (APPROVE/CHANGES_REQUESTED), `sd-scout` (skills), `sd-researcher` (internet). Invócalos por nombre; ver spec/04-EJERCITO.md
- **PROTOCOLO DE EJECUCIÓN OBLIGATORIO** (el usuario lo dejó claro: los agentes
  SE USAN en cada trabajo, no son decorativos):
  1. Toda petición se trata según el flujo SDD: si es historia nueva → spec en
     `spec/02-REQUISITOS.md` + plan aprobado por el usuario ANTES de codificar.
  2. El coordinador pregunta (ask_user) ante cualquier decisión no trivial.
  3. Nada está HECHO sin: **PASS del tester** (evidencia real ejecutada: build,
     lint, e2e con salida pegada) **+ APPROVE del reviewer** (revisión completa
     de los archivos tocados, no solo del diff mental).
  4. El papel del tester/reviewer se ejercita SIEMPRE como paso explícito y
     separado, con veredicto explícito en memory.md, aunque el agente principal
     ejecute la implementación en la misma sesión.
  5. Tras un refactor de renombrado: re-leer el archivo completo (lección del
     bug "win is not defined").
- `memory.md` — bitácora del proyecto: decisiones, pruebas y resultados con fecha
- `scripts/` — arranque/parada del stack local y prueba de humo end-to-end
- `vendor/ACE-Step-1.5/` — motor de música (repo externo; Python configurado en `backend/config.py`, actualmente `.venv311/Scripts/python.exe`, Python 3.11)
- Data flow (producto): petición → music-orchestrator → music-composer (spec) → audio-engineer (generación real) → verificación → bitácora en memory.md
- Data flow (metodología): usuario (orchestrator supremo) → sd-coordinator [pregunta antes de decidir] → sd-scout + sd-researcher → sd-editor → sd-reviewer (APPROVE) → sd-tester (PASS) → memory.md → HECHO
  - Motor: `POST /music/generate` → ACE-Step `/release_task` → sondeo `/query_result` → descarga `/v1/audio` → verificación con pydub → `GET /music/audio/{name}`

## Conventions
- VRAM: turbo y SFT se han ejecutado en la GPU de 8 GB del equipo; perfil vigente SFT en toda la app, tier3/tier4 con offload. Mediciones históricas no acreditan margen actual. XL y SFT-stems no están instalados; `acestep-v15-base` sí está instalado y es opción en la UI, pero no es el perfil vigente ni sustituye a SFT. Lego/Extract/Complete siguen sin autorizar con los checkpoints actuales
- Si una generación falla: el error real viaja en `job["error"]` y en `logs/acestep-api.err.log`; nunca se maquilla
- REGLAS INNEGOCIABLES (todos los agentes):
  - NO HARDCODE: valores en config/parámetros, nunca mágicos en código
  - NO STUB: todo código se ejecuta de verdad; cero placeholders ni éxitos falsos
  - NO FAKE: verificación con ejecución real (archivo existe, duración > 0, código de salida 0)
  - LOCAL-FIRST: generación en la máquina del usuario; dependencias de red se declaran en memory.md
  - BITÁCORA: cada decisión/prueba se anota en memory.md con fecha
- Formato/linting: ESLint 9 flat config (`frontend/eslint.config.js`); Tailwind utility-first con tokens en `frontend/src/index.css`
- Versión y entrega (regla del usuario, 2026-11-13): cada cambio de producto se anota en `memory.md`, sube `version` en `frontend/package.json` (fuente única; la UI la muestra con `__APP_VERSION__` y en el título), se reconstruye `frontend/dist` (`npm run build`) y se recompila `Musicia.exe` (`scripts/build_launcher.ps1`); nunca se entrega un EXE con la versión anterior
- Patterns to follow: especificaciones de canción como datos (JSON), servicios de backend como clases estáticas con loguru
- Things to avoid: endpoints mock, datos inventados, constantes mágicas, servicios en la nube sin declarar en la bitácora
