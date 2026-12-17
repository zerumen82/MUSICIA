# 🎵 Musicia

Estudio musical local para Windows: crea canciones instrumentales o con voz cantada, trabaja sobre tus audios y mezcla pistas con FastAPI, React/Vite y Electron. El canto lo genera ACE-Step; la locución edge-tts se retiró.

## Qué puede hacer

- **CREAR** — Prompt editable, letra e idioma opcionales; BPM, tono, compás, semilla y variantes. MEJORAR propone un borrador optativo.
- **SUBIR** — MP3/WAV, análisis DSP y análisis local revisable de la fuente. REMIX trabaja sobre el original mediante cover, repaint o separación de voz, batería, bajo y acompañamiento restante, con BPM común para las pistas y duración mayor por repetición de partes con transiciones.
- **MEZCLA** — Pistas de biblioteca y subidas, volúmenes, fundidos, cuadre cuando el tempo es fiable y normalización con ffmpeg.
- **BIBLIOTECA** — Audios, fichas de generación, renombrado, descarga y herramientas por pista. Los trabajos muestran fase y errores reales.

El plan R9/R10 está en corrección tras la auditoría del 2026-10-13. La implementación existente y las pruebas parciales no acreditan su cierre completo: consulta [pendientes](spec/03-PENDIENTES.md), [criterios del plan](spec/06-REMIX-INTEGRAL.md) y [bitácora](memory.md). La ampliación R11 (BPM común por pistas y duración mayor por repetición de partes) quedó cerrada a nivel técnico el 2026-10-14 con PASS del tester y APPROVE del reviewer, sin cerrar R9/R10. El 2026-10-14 se comprobó además, con los dos audios reales del usuario, que el BPM común todavía no es fiable en uso general (octava del BPM original y BPM no cumplido en canción completa): está abierto como [B6](spec/03-PENDIENTES.md). La adecuación musical requiere escucha del usuario.

## Arquitectura

| Componente | Tecnología | Puerto local |
|---|---|---|
| Ventana | Electron + React/Vite/Tailwind | — |
| API y UI de producción | FastAPI, `backend/venv` | 8000 |
| Motor musical | ACE-Step 1.5, venv propio en `vendor/` | 8001 |
| Separación | Demucs, `backend/demucs-venv` | invocado por la API |
| Exportación DAW | Basic Pitch, `backend/basicpitch-venv` (opcional) | invocado por la API |

El perfil aprobado usa **SFT en toda la app**, 50 pasos, guidance 9 y `thinking`/`use_format` apagados; CREAR mantiene su lote global de 2 variantes por defecto, mientras remix y modo voz usan 1 copia por defecto (`remix_batch_size=1`, `vocal_base_batch_size=1`; el lote 2 es opción explícita). Los valores efectivos proceden de configuración y de los controles explícitos. Generación y separación se serializan para la GPU NVIDIA de 8 GB verificada en este equipo. La documentación de módulos y contratos está en [arquitectura](spec/01-ARQUITECTURA.md).

## Puesta en marcha

Con las dependencias y pesos ya instalados:

```powershell
# Desde la raíz: motor + API + ventana Electron
powershell -ExecutionPolicy Bypass -File scripts/open_musicia.ps1

# API con el motor en reposo (se inicia al enviar trabajo)
powershell -ExecutionPolicy Bypass -File scripts/start_local.ps1

# Solo para calentar ACE-Step explícitamente
powershell -ExecutionPolicy Bypass -File scripts/start_local.ps1 -ConMotor

# Parar servicios
powershell -ExecutionPolicy Bypass -File scripts/stop_local.ps1
```

Después de cambiar el frontend, ejecutar `npm run build` dentro de `frontend/`: la API sirve `frontend/dist` en `/`. Para desarrollo con HMR, usar `npm run dev` en ese directorio. La X se ignora: no cierra ni esconde la ventana. SALIR detiene los servicios y cierra la aplicación. PARAR marca la operación cancelada; el motor propio se detiene al terminar la última operación activa.

Requisitos del entorno: Windows, ffmpeg/ffprobe en PATH, los venv del backend y motor, Node compatible con el Vite instalado y GPU NVIDIA recomendada. El lanzador usa el entorno ACE-Step Python 3.11 en `vendor/ACE-Step-1.5/.venv311`; para recrearlo:

```powershell
Push-Location vendor\ACE-Step-1.5
$env:UV_PROJECT_ENVIRONMENT = '.venv311'
uv sync --python 3.11 --locked --no-dev --no-install-project
Pop-Location
```

La instalación fijada incluye Triton y FlashAttention para Windows; el entorno `.venv` existente queda disponible como alternativa mediante `acestep.python_path` en `backend/config.json`. La instalación inicial descarga varios GB de dependencias y los pesos del motor y de Demucs necesitan red.

El arranque usa directamente el modelo y LM configurados. Los ajustes `acestep.offload_to_cpu` y `acestep.lm_offload_to_cpu` están activos para compartir la GPU de 8 GB; el DiT **no** se descarga a CPU (`offload_dit_to_cpu` está en `false` a propósito, porque en CPU la difusión es lentísima). Ninguno de esos ajustes cambia SFT/50 pasos/guidance 9/lote 2. NumPy figura en los requisitos del backend para procesar audio sin duplicar grabaciones enteras. El supervisor preserva el motor presente aunque `/health` tarde; para recuperar uno realmente bloqueado se necesita rearme explícito.

## Novedades recientes

- **1.3.108**: mejoras UI biblioteca/resultado remix (filtro+búsqueda, progreso DAW por pasos, botón DAW compacto, badge ZIP DAW listo, bloque “por qué pudo sonar así”).
- **1.3.107 (R30)**: exportación DAW desde Biblioteca (ZIP: stems WAV + MIDI aproximado por stem + `metadata.json`). MIDI transcrito desde audio (aproximado), no proyecto `.flp/.als`.
- **1.3.96–1.3.106**: transparencia de remix (tarea/fuerza/procedencia/prompt efectivo en preview), avisos de traducción de estilo, normalización de octava BPM con referencia solicitada/fuente y ajuste DSP en CREAR cuando procede; correcciones de fidelidad de remix (ver `memory.md`/`spec/02`).

## Verificación

Hay suites backend `backend/test_*.py` (unittest) y frontend `frontend/src/*.test.js` (Node, `npm test`). Suite vigente el 2026-12-17: **659 backend (656 PASS/3 omitidos)** y **130 frontend**, lint/build verdes (producto en 1.3.108). Las cifras de la auditoría del 2026-10-13 (164 backend y 8 frontend) y de la revisión del 2026-10-14 (203 backend y 42 frontend) son referencias fechadas, no el cierre de R9/R10.

```powershell
# Prueba oficial: genera música local y valida el MP3 con ffprobe
powershell -ExecutionPolicy Bypass -File scripts/verify_e2e.ps1 -Seconds 30
```

Un cierre exige ejecución real de los recorridos afectados, lint/build verdes, **PASS del tester + APPROVE del reviewer**, con evidencia en `memory.md`.

## Privacidad y estructura

La generación, análisis, separación y mezcla se ejecutan en la máquina del usuario. Las descargas iniciales y cualquier dependencia de red se declaran en la bitácora. No se instala ni se descarga nada por abrir estos documentos.

---

## Autor

Firmado por **pillsoft**. Proyecto Musicia — estudio musical local con IA.
