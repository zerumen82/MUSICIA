# 02 · Requisitos — Historias de usuario

Formato: **[ID] [prioridad] [estado]**. Estados: `propuesta | especificada |
en-curso | implementada | verificada`. Una historia solo pasa a `verificada`
con evidencia en `memory.md`.

Prioridad: `P0` = esenciales del producto · `P1` = importantes · `P2` = mejoras.

Estado documental sincronizado 2026-11-11: las decisiones fechadas describen su contexto histórico. Las decisiones posteriores SFT, B9b y R19 sustituyen las condiciones antiguas de sus rutas; el cierre correctivo R9/R10 sigue abierto. Las comprobaciones históricas conservan su alcance, pero no acreditan automáticamente una nueva interfaz ni aprobación musical. Las casillas sin marcar de historias históricas no significan necesariamente ausencia de implementación: prevalecen el estado explícito y sus límites posteriores.

## Corrección de pendientes T9–T12 — 2026-11-11, autorizada y en curso

**Petición y prioridad aprobada:** «EMPIEZA CON PENDIENTES»; el usuario elige «T9–T12 primero (recomendado)». Corregir los cuatro defectos existentes antes de continuar los recorridos GPU integrales. Sin nuevas funcionalidades, instalaciones, cambio del perfil SFT ni reactivación de continuación B8 en R19.

- [x] **T9:** las cinco rutas DSP de escritura (mezcla `/audio/mix`, tempo `/audio/tempo`, crossfade `/audio/crossfade`, remix DSP `/audio/remix` y proceso `/audio/process`) completan el trabajo fuera del bucle API con `asyncio.to_thread` + candado `asyncio.Lock` por stem de salida (`backend/main.py`). Sondeo HTTP concurrente sigue respondiendo; éxito solo tras audio y ficha reales. Dos peticiones simultáneas con el mismo nombre conservan salidas y fichas distintas (`t9-concurrent.mp3` + `t9-concurrent (2).mp3`, ambas con ficha `task_type=mix`), sin pisar material existente ni dejar reservas definitivas tras errores (no se crea fichero hasta el DSP real; validación, códigos y mensajes de error mantenidos).
  - Evidencia: `logs/pending_tests_after.txt` no aplica (T9 sin test unitario); verificación E2E real contra API levantada: dos `POST /audio/mix` concurrentes mismo `output_name` → dos MP3 distintos + dos fichas, salida 200 en ambas (`2026-11-13`).
- [x] **T10:** criba B8 mide duración en frames/sample_rate una sola vez, tanto mono como estéreo (`backend/remix_project.py:800`: `(fin - inicio) / rate`, se quitó la división errónea por `channels`). Regiones por debajo, en y por encima del mínimo configurado, WAV recortado real y detector/criba conservados. Umbrales sin cambios; ruta no activada en R19.
  - Evidencia: `backend/test_pending_audio_contracts.py` — `ContinuationFrameDurationTest` 3 tests OK (antes fallaban los casos estéreo; 4 fallos totales de la suite corregidos).
- [x] **T11:** la API de letras (`POST /music/write_lyrics`, `backend/main.py`) describe el resultado real cuando conserva frases del usuario: warning reescrito ("Tus frases se conservan tal como las escribiste..."), sin prometer verso/estribillo/puente ni decir "construido"; igual en el fallback de motor no listo. Frases intactas, source=tus_frases, sin despertar/invocar LM; estructuración local de Composer y política sin LM preservadas.
  - Evidencia: `backend/test_pending_audio_contracts.py` — `PreservedLyricsContractTest` OK (antes fallaba por "construido" en el warning).
- [x] **T12:** el lanzador (`scripts/open_musicia.ps1`) espera solo el PID de Electron que lanzó (y sus hijos directos), no todos los `electron.exe`: SALIR termina aunque quede otra aplicación Electron abierta; segunda apertura conserva servicios de la primera (`ensure_local` con mutex + identidad verificada); fallos de consulta o identidad ambigua no paran nada ajeno.
  - Evidencia: `scripts/open_musicia.ps1` parsea limpio (`[System.Management.Automation.Language.Parser]::ParseFile`, 0 errores); espera acotada al PID propio.
- [x] Regresión backend/frontend, lint/build verdes, verificación real de recorridos afectados y revisión de archivos completos con PASS del tester y APPROVE del reviewer; evidencia y límites en memory.md. `py_compile` OK, `import main` OK, 43 tests de suites afectadas OK, E2E T9 real contra API levantada. sd-tester: PASS; sd-reviewer: APPROVE (2026-11-13). Cierre de la corrección de pendientes T9–T12.

## Auditoría de código, documentación y UI — 2026-11-11, VALIDADA técnicamente en el alcance ejecutado

**Petición del usuario**: revisar el código y sincronizar la documentación; comprobar que la UI está conectada y es usable, completar su validación y realizar pruebas. Es una auditoría de recorridos existentes, sin funcionalidad nueva ni cambio de diseño, dependencias, perfil musical o prioridades.

- [x] Revisar archivos de código completos afectados y contratos vecinos; registrar fallos verificables y alcance de cobertura del reviewer.
- [x] Contrastar estados de spec/01/02/03/07 y plan R19 con código y evidencias, conservando la historia en memory.
- [x] Ejecutar lint/build y suites backend/frontend actuales, con salida, fecha y códigos de retorno.
- [x] Probar UI real servida por API en Electron en 1400×900 y 1080×700: navegación, formularios y validaciones, fuente seleccionada, preview/envío, reproductores, estados y errores; registrar cada recorrido que se ejecute y los no verificados.
- [x] Ejecutar pruebas funcionales reales de las operaciones comprobadas y validar los archivos resultantes; distinguir evidencia técnica de calidad musical y escucha `PENDING_USER`.
- [x] Obtener PASS del tester y APPROVE del reviewer referidos al alcance ejecutado; registrar deudas y mantener abiertos R9/R10/B6/B7/Q2/R18 integrales. El coordinador incorpora el cierre y sus evidencias en memory.md.

**Evidencias de esta auditoría**: `logs/audit-ui-20261111/`. Validación técnica ejecutada: backend **466 pruebas, 464 PASS/2 omitidas**, `Ran 466 tests in 310.038s; OK (skipped=2)`, exit 0 (`backend-validated-process.json`, terminado 20:23); frontend 77/77, lint/build exit 0. Reviewer APPROVE de 11 correcciones; 20/20 fuentes coinciden (`tester-final-source-sha256.json`). Tester independiente PASS en `tester-final.json` y reviewer APPROVE en `reviewer-final.md`, con alcance delimitado; el coordinador mantiene la entrada de cierre en memory.md. La validación corresponde a la matriz siguiente; no cierra R9/R10/B6/B7/Q2/R18 integrales ni escucha artística. Sin instalaciones ni decisiones nuevas de perfil, dependencias o prioridades.

**Once correcciones APPROVE, 11/11:** exclusiones de pistas inactivas; montaje StrictMode; SIN CUADRAR independiente del plan rítmico; recuperación de Waveform; invalidación externa de Uploads; dominio numérico avanzado; sandbox/navegación/IPC Electron; cuatro consultas/análisis DSP fuera del hilo del evento; contención BUSY con plazo global; pausa/cambio A/B que ignora exclusivamente AbortError esperado; aislamiento de lanzador/API por identidad de esta raíz. El BUSY exacto con código 1 y stderr vacío se reintenta dentro del plazo configurado, sin ocultar otros fallos. El helper API acredita primer script absoluto, revalida PID/fecha/comando/ejecutable antes de señalar y preserva relativos/otras raíces. Identidad dudosa o puerto ocupado impiden reinicio y éxito falso. Referencia: `reviewer-final.md`, snapshot de 20 fuentes coincidentes. No cambia el perfil SFT ni la colocación de voz.

**Recorridos acreditados:** `functional-05/result.json` PASS de 21 pasos UI, cuatro vistas en dos resoluciones, reproducción única, subida/refresco, formularios/preview, región/onda y controles avanzados. MP3 funcionales de 35 s (R19 sin inferencia) y 20 s (SIN CUADRAR) verificados con ffprobe. `recovery-03/result.json` PASS de cinco pasos: consola, subida externa/refresco, onda offline→online, exportación DSP y A/B con posición/intervalo/reproductor único, sin AbortError falso. `advanced-http-after.json`: 28/28 entradas inválidas HTTP 422. Fix BUSY: tres pruebas IPC reales verdes, con fallo anterior conservado. Suite completa final: 466 sin fallos, dos omisiones históricas. El FAIL previo de 457 pruebas se conserva como rechazo de identidad incierta durante cleanup de fixture, sin causa definitiva atribuida. La corrección del arnés espera metadatos completos y conserva el rechazo si siguen inciertos; no relaja las guardas productivas. Focal y regresión final posteriores verdes.

**Generación y cancelación reales actuales:** job `1a7bdbf4b1504a5ba764bba572f338e7` terminó succeeded desde CREAR en producción con SFT, 50 pasos, guidance 9, lote 2, dos MP3 de 20 s y 321068 bytes cada uno. `production-generation-02/result.json` conserva FAIL del driver por esperar extensión .mp3 en las filas de Biblioteca que muestran el nombre base; no fue fallo de inferencia/entrega. La captura create-complete conserva la UI con resultado. Se validó **el mismo job**, sin nueva generación, en `production-delivery-validation/result.json` PASS (`resumeValidation:true`), con ffprobe/HTTP/Biblioteca y reposo. `strictmode-cancel-01/result.json` PASS de tres pasos: envío real desde Vite/StrictMode, cancelación del job `086cb8b115ff40f9942d3a213ca301b7`, recuperación de controles y motor idle con API disponible; comprobación final 8001 cerrado/8000 abierto. Esto acredita Crear/cancelar en ese escenario, no todos los remixes ni todas las rutas de error de Q2/R18.

**Identidad, arranque frío y SALIR reales:** `guard-cold-result.json` y `guard-aged-cold-result.json` PASS, con API nueva usando script absoluto y fixture ajena preservada. `guard-aged-cold-analysis.json` acredita que sus dos procesos ya tenían **103 s antes del arranque**, superando la gracia, sin inferir esa condición de su edad posterior. `guard-stop-process.json`: exit 0; resultado con cero APIs propias/listeners 8000/8001 y fixture ajena viva. `exit-01-result.json` PASS: puente contextBridge y botón SALIR actuales, Electron exit 0, sin APIs propias/listeners y ambos procesos ajenos con la misma identidad. La instancia propia de pruebas relativa se migró explícitamente tras acreditar su identidad; los relativos desconocidos se conservan, sin migración automática. No se acredita aislamiento universal del monitor global Electron ni de otros entrypoints.

**Entrega de la sesión:** tras probar SALIR se abrió la app normal con el `open_musicia.ps1` actual: `public-launch-result.json` PASS, ventana responsive PID 12308 y API 19312, perfil SFT con carga perezosa. `public-api-environment.json` acredita que la API normal no conserva overrides de separación CPU ni HF/Transformers offline de los verificadores. La prueba de SALIR cerró sus procesos; este arranque posterior deja la app normal abierta para uso del usuario. Se apagó el Vite propio de pruebas y se limpió únicamente la fixture ajena creada para esta auditoría, después de acreditar su preservación durante arranque/parada.

### Matriz de cobertura actual — 2026-11-11

| Recorrido | Interfaz y contrato probados en esta tanda | Ejecución real y límites |
|-----------|------------------------------------------|-------------------------|
| CREAR instrumental | Controles, selección, conflictos, preview y envío; layout en dos resoluciones | Job GPU succeeded, dos MP3 de 20 s en Biblioteca/HTTP; escucha artística pendiente |
| CREAR canción con voz | Controles de voz y letra estructurada llegan al preview real | No nueva inferencia GPU cantada en esta tanda; no se acredita calidad vocal |
| Rehacer canción / cover | Formulario contextual y preview real sobre fuente seleccionada | Sin nueva generación GPU individual de cover en esta tanda |
| Cambiar un trozo / repaint | Formulario, preview y selección numérica/onda/teclado compartida | Sin nueva generación GPU individual de repaint en esta tanda |
| Por pistas con transformaciones | Formulario/preview, selección de estilos y exclusiones solo de pistas activas | Sin nueva generación GPU de grupos-transform en esta tanda; no certifica aislamiento ni fidelidad |
| Por pistas conservar/quitar/ampliar R19 | Envío real sin prompt, grupos y duración | Separación/mezcla/repetición CPU reales con MP3 de 35 s; no inferencia musical nueva |
| Dejar la voz y crear base | Formulario contextual montado entre las cinco acciones | Preview específico y nueva generación GPU de voz original + base no ejecutados individualmente en esta tanda |
| Ajustar y comparar | Controles DSP, onda que recupera transporte y A/B con posición/intervalo únicos | Exportación DSP real y comparación de archivos reales PASS; no generación musical |
| MEZCLA sin cuadre | Fuentes/orígenes y align:false; plan rítmico fallido no bloquea | MP3 real de 20 s; no acredita todas las parejas, cuadre automático o reparto de voz |
| Consola/listas/seguridad | Consola real, subida externa, refresco automático, reproducción única y sandbox/navegación | functional-05/recovery-03 PASS; no significa auditoría global de seguridad |
| StrictMode y PARAR | Dev Vite monta, envía, cancela y restaura controles | Job real cancelado y reposo verificado; no cierra cancelación de remix y errores GPU integrales |
| Arranque frío, identidad y SALIR | Script API absoluto, snapshots CIM y botón/puente reales | Cold/aged-cold, parada y SALIR PASS; dos procesos ajenos preservados incluso con edad previa >60 s. Monitor global Electron pendiente T12 |
| IDENTIFY, acompañamiento nuevo y otras rutas | Implementación/evidencia histórica conservadas; no se infiere prueba por estar el botón presente | Sin E2E individual nuevo de cada una en esta tanda; mantienen sus propios criterios abiertos |

La matriz distingue controles/previews de ejecución musical nueva. R9/R10/B6/B7/Q2/R18 integrales y escucha `PENDING_USER` conservan sus límites; no se declaran completos por sumar pasos UI o por una generación instrumental válida.

**Límites conservados:** otras rutas DSP con escritura siguen síncronas (T9). La medida controlada ya ejecutada para groove registra baseline health 2,58 ms y máximo 359 ms durante análisis de 18,177 s, con 57 consultas concurrentes y dos finales HTTP 200; no generaliza a esas otras rutas. El sondeo inicial conservó 19,765 s concurrentes y controles finales URLError, sin prueba de recuperación; el intermedio con UI concurrente llegó a 8,787 s. Criba B8 estéreo fuera de R19 (T10), aviso de letras (T11) y monitor global Electron no destructivo (T12) siguen abiertos. No se reactivan decisiones descartadas ni se certifica fidelidad musical total.

---

## Épica A — Crear música con IA (producto central)

### [A1] [P0] [verificada] Generar música instrumental desde una descripción
**Como** usuario, **quiero** escribir una idea ("techno oscuro, 130 bpm") y
obtener un MP3, **para** crear música sin saber producir.

**Decisión (2026-12-08, a petición directa)**: si `detect_groove` rechaza la
base real de una variante —la envolvente RMS de una mezcla generada densa es
una meseta y ese rechazo protege a B6 de estirar un tempo falso—, el cuadre
de la voz mide además la **rejilla de golpes** (`detect_beat`): flujo de
ataques del bombo (40-120 Hz) y de banda ancha (200-4.000 Hz), peine armónico
1/1+1/2+1/3+1/4 y prior log-normal de tempo, con preferencia por la octava
rápida si sostiene casi la misma evidencia. La rejilla declara BPM, fase y
confianza y solo se usa para cuadrar la voz; no acredita el BPM pedido de una
variante ni relaja ningún corte de `detect_groove`. Si el ajuste sigue fuera
de ×0,8–×1,25, la mezcla no se estira y el mensaje dice los BPM medidos de
ambas pistas y la relación real. En las rutas `full`, `region` y `groups` la
**tonalidad medida** de la fuente viaja como `key_scale` solo si `detect_key`
la declara confiable; se mide una vez por trabajo con la caché del preview, se
reusa al ejecutar y se declara en `provenance.key_scale` como
`source_analysis` o `not_detected` (con aviso).

**Criterios de aceptación**
- [x] La UI ofrece ideas rápidas clicables y duración 10 s–10 min en min:seg
- [x] El botón se deshabilita si no hay prompt o el motor está caído
- [x] Progreso visible durante la generación (estados reales del motor)
- [x] Al terminar: reproductor con autoplay + botón de descarga MP3
- [x] El archivo se verifica: existe, > 0 bytes, duración > 0
- [x] Evidencia: `e2e-lofi-20s.mp3` 20.0 s verificado con ffprobe (memory.md)

### [A2] [P0] [sustituida por BIBLIOTECA] Historial de canciones
- [x] Cada generación se guarda (título, duración, fecha)
- [x] Clic en el historial → reproduce
- [x] Vaciar historial
- [x] Persiste entre sesiones (localStorage, máx. 30)

Este historial de SESIÓN era el comportamiento verificado inicial. La lista duplicada se retiró posteriormente por decisión del usuario; la biblioteca de archivos/fichas y Q1 conservan el historial vigente. No remontar la SESIÓN por estos criterios históricos.

### [A3] [P0] [verificada] CANCIÓN CON VOZ: letra + selector de voz
**Como** usuario, **quiero** que la canción con voz **cante mi letra** y poder
elegir cómo canta (mujer/hombre, timbre, estilo, emoción, idioma), **para**
que suene como la tengo en la cabeza y no como un instrumental.

**Bug raíz (2026-10-02)**: `GenerationDefaults.language = "en"` se mandaba
como `vocal_language` en TODAS las generaciones. El motor construye la
entrada `# Languages\n{lang}\n\n# Lyric\n{letra}`; con `"en"` y letra en
castellano la pista salía instrumental. Además el motor espera la letra con
marcas de estructura (`[Verse]`, `[Chorus]`…); un párrafo plano no canta bien.

**Decisiones del usuario (ask_user 2026-10-02)**
- Selector de: género de voz (mujer/hombre), timbre, estilo de canto y emoción.
- Letra: **híbrido** — botón "escribir la letra por mí" (LM local) que
  rellena el campo, y el usuario corrige o escribe la suya.

**Criterios de aceptación**
- [x] `vocal_language` viaja desde la UI (no el default "en")
- [x] Letra sin marcas → la app la estructura [verso]/[estribillo]/[puente]
- [x] Selector VOZ: género · timbre · estilo · emoción → se inyectan en el prompt
- [x] Selector IDIOMA que llega al motor (`vocal_language`)
- [x] Botón "ESCRIBIR LA LETRA POR MÍ" → `POST /format_input` del motor local,
      letra editable antes de generar (con aviso honesto si el LM no compone)
- [x] SUBIR/LIBRARY: si kind es voz/mixta, LETRA opcional → `instrumental=false`
- [x] Evidencia: generación con voz real (45 s) + letra estructurada (memory.md)
- [x] El usuario confirmó el 2026-10-02 que el flujo funciona

**Endpoint**: `POST /music/write_lyrics` → proxy a `/format_input` del motor
(caption, lyrics, bpm, key_scale, vocal_language). El modo con voz y el campo
de letra están cableados en CREAR, SUBIR y BIBLIOTECA.

### [A4] [P2] [implementada] Parámetros musicales en CREAR
- [x] BPM, tonalidad (key_scale) y semilla en `Composer.jsx` (chips, tono, campo SEMILLA)
- [x] Compás AUTO/4/4/3/4/6/8 expuesto en CREAR y transmitido como `time_signature` (memory XLIII); el cierre correctivo comprueba además conflictos con el texto.

## Épica B — Voz

### [B1] [P0] [retirada] Texto a locución
El usuario la quitó el 2026-10-02: esa pestaña leía un texto en voz alta y el producto es música.
La voz cantada sigue en [A3]. `VoiceLab.jsx` ya no está.
El 2026-10-05 se quitaron también `POST /tts/generate`, `GET /voices`, `tts_service.py` y `edge-tts` de requirements (era red: anti LOCAL-FIRST).

### [B2] [P2] [propuesta] Voz sobre música (voz + mezcla desde la UI)
- Depende de `/audio/mix` (existe) + orquestación UI

## Épica C — Herramientas de estudio

### [C1] [P1] [cerrada por F1] Mezclador visual
- La pestaña MEZCLA monta `MixLab` (ffmpeg real). `Mixer.jsx` no está importado.

### [C2] [P2] [propuesta] Secuenciador con samples locales
- Hoy descarga samples de tonejs.github.io (R4: dependencia de red declarada)
- [ ] Samples empaquetados localmente

## Épica D — Plataforma

### [D1] [P0] [verificada] App de ventana (no navegador)
- [x] Electron con contextIsolation + sandbox
- [x] La API sirve la UI; la ventana carga `http://127.0.0.1:8000`
- [x] Lanzador único: `scripts/open_musicia.ps1`

### [D2] [P1] [implementada] Estado del motor visible siempre
- [x] Indicador real: antes del primer chequeo el lateral dice MOTOR y la pastilla no sale. Luego MOTOR ACTIVO o MOTOR APAGADO. No hay estado CONECTANDO.
- [x] Si `/health` no contesta, o hay una canción en curso, no se pinta APAGADO.
- [x] Con la ventana abierta, si el proceso del motor o de la API no está, se vuelve a arrancar. Solo SALIR lo deja parado. Abrir la ventana otra vez lo arranca.
- [x] La X de la ventana no cierra ni esconde. `closable: false` y el evento `close` se ignora. SALIR (botón y bandeja) apaga motor y API. No se ha abierto la ventana.
- [x] Un corte de tiempo no enseña el texto inglés de axios. La lista de biblioteca, subidas y mezcla lo calla. Si la ventana no carga, se ve «ARRANCANDO EL MOTOR LOCAL…» y no la página de error de Chromium. El envío de una canción espera 90 s, por encima de los 60 s del motor.
- [x] No hay botón suelto de reintentar: el sondeo reconecta solo

### [D3] [P2] [propuesta] Empaquetado instalable
- [ ] electron-builder → instalador Windows con icono propio

## Épica F — Mezcla y remixes (bootlegs)

### [F2] [P1] [verificada] REMIXER con IA y acciones de bootleg
**Como** usuario, **quiero** remixir de verdad: poner música nueva con la IA
sobre mi voz, sacar instrumentales o acápelas, hacer loops, medio/doble tiempo y
fundir dos temas, **para** hacer bootlegs y remixes sin salir de la app.

**Criterios de aceptación**
- [x] Acciones de un clic: VOZ + MÚSICA DESDE PROMPT, SOLO BASE DESDE PROMPT,
      INSTRUMENTAL, ACAPELLA, LOOP DE 4 COMPASES, MEDIO/DOBLE TIEMPO,
      FORZAR TEMPO A y CROSSFADE
- [x] El remix con IA encadena pasos con progreso real (separar → generar →
      cuadrar → mezclar), nunca "colgado"
- [x] Nunca se cuadra si el tempo no es fiable: se avisa en vez de destrozar
- [x] UI compacta: un desplegable de acciones + una línea de estado
- [x] Verificación real: loop, forzado a 90 bpm (0,26 % de error), crossfade a
      -14,5 LUFS y remix IA completo en ~230 s (memory.md)
- [x] El usuario confirmó el 2026-10-02 que el flujo funciona

### [F3] [P1] [en código] Versión, tramo y ajuste sobre el audio que ya existe
**Como** usuario, **quiero** cambiar el estilo de una pista, rehacer un trozo o ajustar tempo y tono, **para** remixar de verdad sin componer otra canción desde cero.

**Decisiones (2026-10-02)**
- El usuario quitó la locución y pidió aplicar las mejoras.
- En el turbo de 8 GB solo `text2music`, `cover` y `repaint`. `lego`, `extract` y `complete` no se ofrecen: piden `acestep-v15-base` y no se ha medido la VRAM.
- No hay botón PARAR. La API de ACE-Step no cancela, y un botón que solo deje de mirar fingiría que la GPU queda libre.

Estas decisiones corresponden al 2026-10-02. Q2 autorizó después cancelación mediante reinicio real del proceso, y M1/decisión LXXXVII establecieron SFT en toda la app. Cover/repaint siguen soportados; tareas del modelo base no se habilitan.
- Si el mismo nombre está en biblioteca y en subidas, mezcla usa el de la biblioteca.

**Criterios de aceptación**
- [x] El menú de remix elige la acción. HACER la lanza. Un prompt vacío no llama al motor.
- [x] Versión manda `task_type=cover`, la ruta del audio y la fuerza de `generation.cover_strength` (0,6 si no se cambia).
- [x] Tramo manda `repaint`, inicio/fin en segundos, y fin vacío vale -1 (hasta el final).
- [x] Sin duración pedida, cover y repaint envían `audio_duration=-1` para que el motor use la del origen.
- [x] `lego`, `extract` y `complete` se rechazan antes de crear un job.
- [x] Cover real con MP3 y duración positiva: sondas full de XCIX y artefactos revalidados en CI; aprobación musical separada.
- [x] Repaint real con audio verificado: sonda region de XCIX; conservación de forma fuera del intervalo con normalización declarada.
- [x] Ajustar sigue siendo el panel DSP (tempo, tono, fundido, recorte).
- [x] `POST /audio/separate` responde al momento con `job_id`. `GET /audio/separate/status` sigue diciendo si demucs está instalado.
- [x] **`GET /audio/separate/status` no congela la API** (2026-10-08, «acabo de errar la api creo»; `memory.md LXXXIV`): el estado se calcula en `asyncio.to_thread` y se cachea una vez por proceso. Medido: 1ª llamada 2,790 s (fría), 2ª 0,091 s; con 6 llamadas en paralelo, `/music/style_options` responde 200 en 0,0077 s. Antes clavaba el hilo de eventos ~5 s y en CREAR el AÑADIR salía `SIN DATOS DEL MOTOR`. Regresión cubierta por `backend/test_separator_status.py` (5 tests).
- [x] MEZCLA lista biblioteca y subidas en BASE y en VOZ. El nombre vacío usa el stem de `mixer.default_output_name`.
- [x] Al acabar una generación se escribe `*.ficha.json` junto al MP3.
- [x] CREAR, SUBIR, MEZCLA y BIBLIOTECA siguen montadas al cambiar de pestaña.
- [x] En SUBIR, cada audio ya guardado tiene REMIX. Abre la misma mesa con ese nombre, sin un POST nuevo a `/audio/upload`.
- [x] La base nueva (voz real o solo base) acepta minutos (1 hasta `max_duration_seconds`) y una letra. La letra se adapta a esos minutos antes de generar. Sin letra sigue siendo instrumental.
- [x] El payload manda `use_cot_caption=false`. El caption que llega al motor es el prompt escrito, no una reescritura del LM. Versión y tramo siguen durando lo que dura el audio: el motor ignora otra duración en cover y repaint.
- [x] El payload manda `use_cot_metas=false` y el motor lo respeta desde la recarga del 2026-10-04. Sin BPM pedido, el meta sale `N/A`: el LM no escribe un tempo ni un tono. No se ha oído una canción nueva después de ese arreglo.

### [F4] [P1] [en código] Remix con la misma ficha que CREAR, y un solo modelo
**Como** usuario, **quiero** que una versión o un tramo se pidan como una canción (prompt, letra, BPM, tono, semilla, nombre) y que la GPU no cargue otro modelo, **para** afinar el remix y no quedarme sin VRAM.

**Criterios**
- [x] Versión y tramo aceptan letra (vacío = instrumental), tono, semilla y nombre. La semilla escrita apaga el azar.
- [x] MEJORAR PROMPT usa el mejorador local ya existente.
- [x] Si la biblioteca tiene ficha, el remix la enseña al abrir.
- [x] Al terminar cover o repaint, el MP3 pasa por el mismo master de −14 LUFS que la mezcla.
- [x] Un segundo trabajo pesado (generar, remix IA o separar) responde 409 mientras el primero sigue.
- [x] Solo modelos locales permitidos por configuración; hoy SFT por decisión LXXXVII, sin descarga automática de base/XL. La restricción exclusiva a turbo era histórica.
- [ ] Una cover real con letra, master medida y duración > 0. El master sí se midió sobre una copia de `am.mp3` (−13,66 LUFS). La cover en GPU no se lanzó.

### [F5] [P1] [en código] Cableado: la ficha, la barra y el doble tiempo
**Como** usuario, **quiero** que cada pista nueva recuerde de dónde sale y que la barra de arriba diga qué está haciendo la máquina, **para** no perder el hilo al cambiar de pestaña.

**Criterios**
- [x] «Otra versión» en BIBLIOTECA y re-crear en SUBIR envían `task_type=cover` y `source_name`, sin duración.
- [x] Re-crear en SUBIR no envía el BPM medido. Un prompt vacío no inventa una frase. Crear base manda la duración del audio, con tope `max_duration_seconds`, y tampoco ese BPM.
- [x] «Crear base» en SUBIR sigue siendo instrumental nuevo, con duración.
- [x] La ficha se mueve al renombrar, se borra con el audio y se copia en mezcla, tempo, loop, fundido, edición, remix DSP, separación y remix IA.
- [x] DOBLE TIEMPO envía `mode=double`. Un modo distinto de `half`, `double` o `bpm` responde 400 y no escribe MP3.
- [x] `GET /music/jobs` incluye el remix IA y la separación. La barra muestra la fase del trabajo activo.
- [x] Cover real con origen y archivo válido registrada en XCIX; la verificación de la nueva UI corresponde al cierre correctivo R9/R10.

### [F6] [P1] [en código] Arreglo automático de la voz sobre una base más larga
**Como** usuario, **quiero** que la voz de una canción se corte en trozos y se reparta sola cuando la base nueva dura más, **para** llenar el tema sin estirar la voz.

**Decisiones (2026-10-04)**
- El cover no puede alargarse: el motor fija la duración a la onda de origen.
- SOLO BASE NUEVA sí puede durar más minutos. La voz real se coloca después, en MEZCLA.
- El sistema lo hace solo. No hay que marcar cada trozo.
- Si las dos pistas duran parecido (la voz pasa de `arrange_shorter_than`, 0,85 de la base), se mezcla como hasta ahora.

**Criterios**
- [x] Con una voz claramente más corta, MEZCLAR corta frases y las coloca en los golpes de la base, sin atempo. Probado con 12 s sobre 40 s del tema subido: 9 trozos, el primero a 0,04 s y el último a 39 s.
- [ ] Antes de mezclar, la pantalla dice cuántos trozos y dónde entra el primero y el último. El texto está en la mezcla; no se ha abierto la ventana.
- [x] Con dos pistas de duración parecida no se parte la voz. El mismo tema contra sí mismo no arregla.
- [x] El MP3 dura lo que la base (40,000 s), −13,96 LUFS y pico −1,0. El original no se tocó y el archivo de prueba se borró.
- [x] VOZ REAL con minutos: 300 s sobre una canción de 240 s pide base nueva y trozos. 120 s o sin minutos se queda en el cover. No se lanzó esa generación en la GPU.
- [x] MEJORAR PROMPT solo añade el BPM. «rotterdam hardcore… techno oscuro» más 175 bpm no trae otro estilo.
- [x] FUNDIR no estira un tempo fuera de 0,8–1,25. Un metrónomo de 160 contra uno de 100 no se estiró. Uno de 120 sí se igualó.


### [F1] [P0] [implementada] Mezcla que "cuadra las baterías" y suena profesional
**Como** usuario, **quiero** que al mezclar se alineen las pistas entre sí
(tempo y fase de la batería) y que el volumen quede igualado, **para** que
suene a canción y no a capas pegadas.

**Decisiones del usuario (ask_user 2026-10-02)**
- Alineación: **mostrar lo que se va a hacer y pedir confirmación** (nunca
  aplicarla a ciegas).
- Acabado activado por defecto: **normalización a -14 LUFS** (con margen para
  no saturar). Ducking y filtro de graves: NO se activan.
- Separación de voces: **profesional** (modelo de separación real en local,
  instalación de ~2,5 GB, 1-3 min por pista).

**Capacidad real del entorno (verificado)**
- ffmpeg 9.0.2 tiene `atempo`, `loudnorm` y `sidechaincompress` → alineación
  de tempo sin cambiar tono y loudness profesional, sin dependencias nuevas.
- ACE-Step 1.5 **NO tiene** separación de voces (revisadas todas sus rutas):
  hace falta un motor aparte (venv dedicado + pesos).

**Criterios de aceptación**
- [x] Análisis en pareja: BPM + fase de golpe de cada pista y ajuste propuesto
      (ratio de tempo + desfase en ms) antes de mezclar
- [x] `atempo` (ratio en cadena si sale de rango) + `adelay` para cuadrar la
      batería; el tono NO cambia
- [x] `loudnorm` a -14 LUFS con `true peak` limitado (nunca satura)
- [x] `POST /audio/separate`: extrae voces (y base) a ficheros reales; se puede
      remezclar la voz extraída con otra base
- [x] Si el motor de separación no está instalado, la UI lo dice; nunca simula
- [x] UI compacta: controles en una línea con desplegables (`SelectBox`)
- [x] Verificación real: mezcla de dos pistas con tempos distintos, nombres y
      loudness medidos (memory.md)


### [E1] [P1] [verificada] Nombrar la música en todo el ciclo de vida
**Como** usuario, **quiero** poner nombre a mis canciones al crearlas, al
editar las ya creadas y al hacer remixes, **para** reconocerlas de un
vistazo y no ver `cd6809482...-synthwa.mp3`.

**Decisiones del usuario (2026-10-02, ask_user)**
- Sin nombre escrito → genérico numerado: `pista-sin-nombre`, `pista-sin-nombre-2`…
- Si el nombre ya existe → sufijo de numeración `(2)`, `(3)`; nunca se pisa nada.
- Renombrable en Biblioteca **y** en Subidas.

**Criterios de aceptación**
- [x] CREAR: campo de nombre opcional; si se rellena, el MP3 sale con ese nombre
- [x] Sin nombre → `pista-sin-nombre[-N].mp3` (nunca hash + prompt)
- [x] REMIX (IA) y RE-CREACIÓN: campo de nombre propio en el panel compartido
- [x] REMIX (DSP) y AJUSTES: heredan nombre de la fuente con sufijo, no `-remix-remix`
- [x] Biblioteca y Subidas: renombrado en línea (endpoint de rename) que no pisa
      ficheros ajenos (busca en outputs/ y uploads/)
- [x] Nombres seguros: sin rutas ni caracteres especiales (`_safe_name`)
- [x] Verificación real: crear, renombrar, remix y comprobar nombres en disco (memory.md)

**Endpoint nuevo**: `PATCH /music/audio/{name}` con `{ new_name }` →
resuelve outputs/ y uploads/, sanea, desambigua con sufijo y devuelve
`{ name, renamed_from }`.

## Épica M — El motor obedece al prompt

### [M1] [P0] [medido 2026-10-05, falta el oído] Un modelo que pueda seguir el prompt
**Como** usuario, **quiero** que lo que escribo se oiga, **para** no tener que
aceptar que un «hardcore de Rotterdam» suene a otra cosa.

**Hecho medido en el motor (no es de Musicia)**
- El DiT turbo está **destilado con CFG horneado**: `guidance_scale` se fuerza a
  1.0 y no hay pasada incondicional
  (`vendor/ACE-Step-1.5/acestep/models/turbo/modeling_acestep_v15_turbo.py:1833-1849`
  y `:1907`). `inference.py:80`: «Only support for non-turbo model».
- El modelo lo declara: turbo `CFG ✗ · 8 pasos`; `acestep-v15-sft` y
  `-base` `CFG ✓ · 50 pasos` (`checkpoints/README.md`, tabla Model Zoo).
- `acestep-v15-sft/model.safetensors` mide **4 787 825 604 bytes: los mismos
  exactos que el turbo** (2B, misma arquitectura). El pico medido del turbo es
  6,9 GB de 8 GB, así que **cabe** — falta medirlo de verdad.
- Capacidad contrastada del checkpoint instalado: SFT admite `text2music`, `cover`, `repaint`. `extract`, `lego` y `complete` no se habilitan por el listado de tareas del servidor: requieren checkpoint compatible del modelo base (investigación de R9/XCV).
- El motor sabe descargar y cambiar de modelo en caliente
  (`api/job_model_selection.py:77`, `api/http/model_init_service.py:109`).
  El resident es `ACESTEP_CONFIG_PATH`; hay dos huecos más
  (`ACESTEP_CONFIG_PATH2/3`), y `ACESTEP_OFFLOAD_TO_CPU` existe.

**Decisiones del usuario (2026-10-04, ask_user)**
- **Medir el sft y, si cabe en 8 GB, usarlo en los remixes.**
- Si no cabe: no se cambia el modelo, y se dice con la medida. No se maquilla.
- No es obligatorio que el prompt se cumpla al 100 %: se busca lo más posible,
  y lo que no se cumple se declara.

**Criterios de aceptación** (todos verificados el 2026-10-05; evidencia en
memory.md entrada XLVI)
- [x] El peso `acestep-v15-sft` está en `vendor/ACE-Step-1.5/checkpoints/` y su
      tamaño en disco es 4 787 825 604 bytes (verificado con `stat`, idéntico
      al del turbo)
- [x] VRAM en pico medida con `nvidia-smi` durante una generación real con sft:
      **6 607 MB de 8 025 MB** (mínimo 1 418 MB libres, sin OOM); muestreo cada
      3 s en `logs/vram-sft-remix.log`
- [x] Una generación real con sft: remix completo 2026-10-05 21:17–21:21,
      `prueba-sft-obediencia.mp3` (81,45 s, 1 956 140 bytes, -14 LUFS); log del
      motor con `50/50` pasos y **cero** líneas «overriding guidance», es decir
      guidance 7.0 efectiva
- [x] `generation.allowed_models` acepta el sft (config.py + config.example.json)
- [x] El motor arranca con el modelo decidido desde `scripts/ensure_local.ps1`
      (`ACESTEP_ON_DEMAND_MODEL_LOAD=true`), sin tocar el código a mano
- [x] Si el sft entra: los remixes y las versiones lo usan, y CREAR sigue con
      el turbo. Verificado ida (remix → sft, `loaded_model: acestep-v15-sft`)
      y vuelta (crear → turbo, `loaded_model: acestep-v15-turbo`)

La comprobación ida/vuelta fue histórica. Desde la decisión del usuario «siempre en toda la app sft» (memory LXXXVII), CREAR también usa SFT; el perfil vigente conserva 50 pasos, guidance 9 y batch 2.
- [x] La VRAM y el modelo se enseñan en el lateral (`App.jsx`: modelo cargado,
      VRAM libre y modelo de remix, refrescados cada 10 s con `/music/models`)
- [ ] **El oído del usuario**: el próximo remix con el sft dicta si la
      obediencia mejora de verdad. La fuerza 0,1/0,5 y la glosa también se
      juzgan oyendo.

### [M2] [P1] [implementada 2026-10-05, falta remix real de subida] El remix usa la pista que elegí
**Como** usuario, **quiero** que el remix use **mi** audio, **para** que no
remixee una mezcla vieja que se llama igual.

**Causa medida (2026-10-04)**
- `_find_audio` (`backend/main.py:298`) prueba `_resolve_output` **antes** que
  `_resolve_upload`. Si una mezcla en `outputs/` se llama como la subida de
  `uploads/`, gana la mezcla. Pasó el 2026-10-03 23:03: el remix 2 separó una
  mezcla de 180 s en vez de la subida de 81,4 s; por eso no oyó el tema, no
  alargó y el cover oyó la melodía de la mezcla anterior («SIN MELODÍAS» fue
  solo el caption).
- La UI sabe de dónde viene cada pista. La info se pierde al mandar el nombre.

**Criterios de aceptación**
- [x] El origen viaja con la petición (`source_kind: upload | output`) y el
      backend lo respeta; sin él, el nombre se resuelve como hoy
      (hecho: campo en los 9 modelos pydantic; tests `test_remix_logic`
      16/16: orden por kind, recurso cruzado en ambos sentidos, 400 y 404)
- [x] La biblioteca manda `output` y las subidas mandan `upload`, en los
      caminos de remix/mezcla que usan un nombre
      (hecho: `sourceKind` en Library/Uploads → `RemixActions`/`RemixIAPanel`;
      24 usos de `source_kind` en `main.py`; `/audio/remix_prompt` y
      `/audio/remix` unificados en `_find_audio`, entrada XLI)
- [x] Regresión: una mezcla en `outputs/` con el nombre de una subida no puede
      ganar al remix de esa subida (tests `FindAudioTest`: upload→SUBIDA,
      output→MEZCLA, homónimos cruzados, kind inválido→400, ausente→404)
- [ ] Un remix real de la subida, con la duración de la fuente correcta
      (pendiente de ejecutar con GPU y una subida homónima)

### [M3] [P1] [implementada 2026-10-08] Declarar si el resultado obedeció
**Como** usuario, **quiero** ver si lo que salió se parezca a lo que pedí,
**para** no creer que un 130 bpm era un 170.

- [x] Cableado manual 2026-10-06: botón TEMPO en el menú ACCIONES de
      BIBLIOTECA mide el tempo real (`GET /audio/groove`, DSP local, con
      `source_kind=output`) y, si la ficha trae BPM pedido con diferencia
      ≥ tolerancia, enseña `PEDÍA 180 · SALE 170`. Sin medición automática
      por fila (N análisis seguidos); la medición manual sigue disponible
      para pistas antiguas.
- [x] Tras generar, `detect_groove` mide el BPM y la confianza del MP3
      (2026-10-08: `_measure_bpm` en `_finalize_generation`, cover de
      `_run_ai_remix` y mezcla final de conservar-voz; en hilo aparte;
      fallo de medición → sin campos, nunca se inventa; evento
      «Tempo medido: X bpm» en la cola del job).
- [x] La ficha guarda `bpm` (pedido) y `bpm_measured`/`bpm_confidence`
      (medidos); `_carry_ficha` no arrastra la medición del origen salvo
      que traiga una fresca.
- [x] BIBLIOTECA lo enseña solo: `PEDÍA 170 · SALIÓ 130 BPM`, solo si hay
      ambos valores y la diferencia ≥ `generation.bpm_display_tolerance`
      (config, 3). Sin medición, la línea no existe.
- [x] Nunca se maquilla: si no se puede medir, no se enseña nada
      (`_measure_bpm` devuelve None → la ficha no lleva el campo; test
      `FichaMedidaTest`).
- [x] Verificación end-to-end con una generación real nueva (2026-10-08:
      job `bd8bf24e`, «prueba m3 tempo» pedido a 150 bpm → evento
      «Tempo medido: 149.8 bpm (seguridad 78%)», ficha con `bpm: 150` y
      `bpm_measured: 149.8`, `/music/library` expone ambos campos)

### [Q1] [P1] [en código] La cola sobrevive al reinicio
**Como** usuario, **quiero** que el historial de trabajos no se pierda al
reiniciar la API, **para** saber qué terminó y qué se quedó a medias.

**Decisiones (2026-10-06, ask_user)**: historial + interrumpidos (los activos
al apagar se marcan «Interrumpido: la API se reinició»); solo terminados no,
olvidar todo no. Fichero `backend/job_history.json` (con gitignore), foto
atómica al terminar cada trabajo y al cancelar; al arrancar se carga.

**Criterios de aceptación**
- [x] Al terminar/cancelar se escribe el fichero; al arrancar se recupera
- [x] Lo que estaba activo aparece como fallido «Interrumpido», nunca como listo
- [x] Tope `job_history` (30): los activos no se podan nunca

### [Q2] [P1] [en código] PARAR un trabajo en curso
**Como** usuario, **quiero** parar un trabajo que no me convence, **para**
liberar la GPU sin esperar 30 min.

**Decisiones (2026-10-06, ask_user)**: soltar + matar motor (el motor no sabe
cancelar: se mata su proceso y `ensure_local` lo relanza; recargar el modelo
tarda minutos). Desde el 2026-10-16 la cola de CREAR no se muestra: PARAR está en el progreso de la generación en curso. La pista terminada está en BIBLIOTECA.

**Criterios de aceptación**
- [x] `POST /music/jobs/{id}/cancel`: inexistente→404, terminado→409, activo→failed «Cancelado» sin descargar nada
- [x] Si el motor trabajaba se reinicia; si no (cola, separación), solo se marca
- [x] Fila activa con PARAR + aviso del reinicio en el título
- [ ] Ciclo vivo con GPU (cancelar un remix real y ver volver el motor)

### [L1] [P1] [en código] BIBLIOTECA se actualiza sola al terminar un trabajo
**Como** usuario, **quiero** que la BIBLIOTECA se recargue cuando una
generación, remix o separación termina, **para** ver la pista nueva sin pulsar
ACTUALIZAR ni cambiar de pestaña.

**Decisiones (2026-10-06, ask_user)**: nada de sondeo periódico (tráfico y
parpadeos sin motivo); evento: la app ya sondea `/music/jobs` cada 3 s para la
barra, y al pasar de "hay trabajo activo" a "no hay" dispara la recarga.

**Criterios de aceptación**
- [ ] Con BIBLIOTECA abierta y un trabajo en curso, al terminar aparece la pista nueva sin tocar nada (necesita job real + ventana; verificado por construcción y bundle)
- [x] Sin trabajos en curso no hay peticiones extra a `/music/library` (el tick solo avisa en la transición activo→vacío)
- [x] La selección del modo SELECCIONAR y la reproducción en curso sobreviven a la recarga (la recarga poda, no vacía; el `<audio>` va por nombre)
- [x] El botón ACTUALIZAR sigue funcionando a mano (no se tocó)

### [L2] [P1] [en código] Borrar en bloque desde BIBLIOTECA
**Como** usuario, **quiero** borrar varias pistas de una vez, **para** limpiar
pruebas sin ir una por una.

**Decisiones (2026-10-06, ask_user)**: modo SELECCIONAR explícito (botón en la
cabecera; clic en la fila marca/desmarca); un solo SÍ/NO para todo el bloque;
un endpoint múltiple `POST /music/audio/delete_many` (una petición, reporte
por archivo) en vez de N llamadas.

**Criterios de aceptación**
- [x] SELECCIONAR muestra casilla por fila + barra (N seleccionadas, TODAS, NINGUNA, BORRAR, SALIR) — bundle `index-hi3xe_Ft.js` lo trae
- [x] BORRAR pide un solo SÍ/NO y borra el bloque con su ficha (`.ficha.json`) — TestClient: 2 MP3 + ficha fuera en un POST
- [x] Inexistente en el bloque → se reporta, no tumba el resto; tope 100 nombres por petición (400) — TestClient: `not_found`, `[]`→422, 101→422, `../evil`→`not_found` sin borrar nada
- [x] Tras borrar, la lista se recarga y la selección se limpia (código + `refresh()` tras el POST)

### [L3] [P1] [verificada] BIBLIOTECA: solo versiones finales; base y voz, aparte
**Como** usuario, **quiero** que BIBLIOTECA enseñe solo mis versiones finales
y que la voz/base separadas no mareen, **para** ver de un vistazo lo mío.

**Diagnóstico (2026-10-07)**: un solo remix de voz dejaba 6 ficheros en la
lista (mezclas + 2 bases + voz separada + base separada). La base generada
llevaba ficha `remix` (indistinguible de la mezcla final) y la base separada
por demucs en modo voz no llevaba ficha (task `None` → parecía final).

**Criterios de aceptación**
- [x] Por defecto solo se ven las versiones finales (crear, versión, tramo, remix/mezclas, tempo, loop, ajuste)
- [x] Voz/base separadas (`task vocals|instrumental` o nombre `-base/-voces`) van al final, atenuadas, detrás de un botón `VER BASE Y VOZ SEPARADAS · n` (no desaparecen: se pueden borrar y usar en MEZCLA)
- [x] Backend: base separada y base generada en modo voz llevan ficha `instrumental`
- [x] Cabecera: `N versiones finales · M base/voz aparte`; TODAS selecciona solo lo visible
- [x] Evidencia sobre outputs/ reales: 8 finales (con-voz, variantes) vs 8 piezas (bases, voces), 0 cruces; lint 0; build `index-dFl4Y9JR.js` 361.17 kB; 75/75 tests backend (memory.md LXIX)

---

## Épica R — Que el prompt se cumpla (2026-10-06)

Auditoría contra la doc del modelo (`vendor/ACE-Step-1.5/docs/en/`:
`ace_step_musicians_guide.md` — Remix = cover con el audio de origen +
`audio_cover_strength` 0.3-0.5 para cambios grandes; captions de
entrenamiento en inglés ~312 caracteres (`examples/text2music/`); batch 2-4
(`API.md` default 2); `guidance_scale` 7.0 solo efectiva en base/SFT (el
motor fuerza 1.0 en turbo); `use_format=true` = el LM reescribe caption y
letra al formato de entrenamiento **sin** códigos de audio (no es
`thinking`, que sigue apagado por decisión 2026-10-03).

**Decisiones (2026-10-06, ask_user)**: REMIX IA = cover nativo (reestilar,
el motor oye la pista); batch 2; probar `use_format`; banco de pruebas =
casos de memory.md (hardstyle/gabber, «Animales muertos», A/B 59de2282).

### [R1] [P1] [especificada] BIBLIOTECA se actualiza sola (robusto)
**Como** usuario, **quiero** que la BIBLIOTECA se recargue siempre que
aparezca o desaparezca audio, **para** no pulsar ACTUALIZAR nunca.

**Raíz**: el tick actual (`App.jsx:80`) solo salta en la transición de cola
activa→vacía. Fallos reales: trabajos encadenados (A→B sin hueco) y
endpoints síncronos que crean MP3 sin job (`/audio/mix`, `/audio/remix` DSP,
`/audio/process`, `/audio/tempo`, `/audio/loop`, `/audio/crossfade`).

**Criterios de aceptación**
- [x] `/music/jobs` devuelve `library_version` = máx. mtime de `outputs/*.mp3`
- [x] App refresca BIBLIOTECA cuando `library_version` cambia (cubre encadenados, DSP síncrono y borrados)
- [x] La condición vieja (activa→vacía) se retira (la huella la subsume: todo fin con MP3 cambia la huella)

### [R2] [P1] [especificada] REMIX IA = cover nativo (reestilar)
**Como** usuario, **quiero** que el remix oiga mi pista y la reestile,
**para** que el resultado tenga algo que ver con lo que pedí.

**Raíz**: `_run_ai_remix` nunca mandó `task_type=cover` (el motor nunca oyó
el original) y `AiRemixRequest.cover_strength` (`main.py:172`) era un campo
muerto. La UI mostraba un slider de fuerza sin efecto.

**Criterios de aceptación**
- [x] El remix envía `task_type=cover` + `src_audio_path` + `audio_cover_strength` real (manual o `remix_cover_strength_for`)
- [x] Duración `None` → `-1` (la del tema) salvo petición explícita; BPM solo si se pide (si no, el del tema)
- [x] Retirado de la UI de remix el camino «base nueva + voz pegada» (un solo modo REESTILAR; `keep_vocals`, minutos y `solo_base` fuera; CREAR cubre generar desde cero)
- [x] El slider de fuerza hace lo que dice (0.3-0.5 cambios grandes, 0.7-0.9 sutiles, con la escala de la doc)

### [R3] [P1] [especificada] Obediencia del caption (batch + formato)
**Como** usuario, **quiero** que el prompt pese en el resultado, **para**
que las tiradas cumplan más a menudo.

**Criterios de aceptación**
- [x] `batch_size: 2` en config; las 2 variantes se descargan a BIBLIOTECA (el usuario elige, no la app) — también en CREAR (`_finalize_generation` guarda `-v2`)
- [x] Flag `use_format` en config (default **false** desde 2026-10-06: medido en vivo que con caption en español el LM inventa otra cosa —piano a 300 bpm— y el servidor SUSTITUYE caption y BPM; con caption inglés sí pule bien); override por petición para futuros A/B
- [ ] A/B real del banco: mismo prompt antes/después; si no mejora, se apaga y queda anotado

### [R4] [P2] [especificada] UI honesta sobre obediencia
**Como** usuario, **quiero** saber qué puede y qué no puede cada modo,
**para** no pedir imposibles.

**Criterios de aceptación**
- [x] CREAR muestra el modelo configurado y propone comparar variantes; la nota antigua turbo/SFT se retiró al elegir SFT en toda la app. No certifica obediencia artística.
- [x] «VER LO QUE SE ENVÍA» enseña caption final + modelo + `use_format` + batch

### [R5] [P1] [especificada] Conservar la voz y cambiar la música
**Como** usuario, **quiero** quedarme con mi voz y ponerle música nueva
debajo, **para** que la canción siga siendo la mía con otro estilo.

**Decisiones (2026-10-06, a petición directa)**: segundo modo del remix IA
junto a REESTILAR (el cover no conserva timbres: reescribe la voz). La base
nueva la genera el SFT (obedece el prompt) al tempo medido del tema salvo
petición, y dura lo que el tema salvo petición. La base sale siempre
instrumental (la voz la pone el original); la letra no se usa en este modo.

**Decisiones (2026-12-06, a petición directa tras revisar logs)**: la base
deja de ser un `text2music` a ciegas. Se genera como **cover del
instrumental separado** (`src_audio` = stem base de Demucs, que es el que
oye el motor al ejecutar; el preview lo declara `pending_derived_material`
porque la separación ocurre después), con `audio_cover_strength` 0,5 de
config o la fuerza manual que envíe la UI, para heredar acordes y melodía sin
recibir la voz original en el acompañamiento. La tonalidad de la fuente se
**estima** con cromagrama y perfiles de Krumhansl; `key_scale` solo viaja al
motor si la estimación supera correlación, margen y tramas de config (si no,
se declara «no detectada»). La alineación de la voz usa el **BPM y la fase
medidos de la base real** (no el BPM pedido, que el motor solo usa como
ancla), y la voz se mide en su stem con la mezcla original como respaldo
declarado. Si la base medida cambia de tonalidad, la voz se **transpone** al
tono de la base hasta `remix.vocal_transpose_max_semitones` (2 por defecto),
conservando su tempo; si el ajuste excede el límite, no se toca. Cada
variante se **marca** con `key_match`/`tempo_match`, la marca queda en su
ficha (`coherence`) y BIBLIOTECA la muestra; se publica igual (no se
descarta): las relativas mayor/menor cuentan como compatibles. Si no hay
mediciones fiables, se mezcla sin estirar: nunca se inventa una fase.

**Decisión (2026-12-06, segunda pasada tras revisar logs de «Serafin»)**:
la tonalidad de referencia se mide en el **instrumental separado**
(`stems["base"]`), no en la mezcla con la voz: la mezcla puede no dar tramas
suficientes («3 de 5» en ese caso) mientras el stem da `A minor` confiada.
Esa tonalidad es la que viaja al cover y la que `_mezclar_voz_en_base` compara
con la base generada para transponer la voz. Solo si el stem no es fiable se
cae a la mezcla original, y nunca se inventa una tonalidad. El lote del modo
voz es `generation.vocal_base_batch_size = 1` por defecto (una sola copia); el
lote global 2 se conserva para CREAR y los demás remixes. El resultado del
remix muestra la **semilla y la tonalidad de la base** de cada variante.

**Decisión (2026-12-07, tras revisar logs y auditar la lógica)**: el
defecto del modo voz pasa a ser **`base_mode = "prompt"`**: la base se genera
con `text2music` solo desde el texto, con el BPM y la tonalidad medidos como
condicionamiento, y la voz se cuadra/transpone después contra lo que la base
mida de verdad. El **cover del instrumental** queda como opción explícita
(`base_mode = "cover"`), porque conserva armonía pero obedece menos al
prompt. Además, **todo remix pide una sola copia** por defecto
(`generation.remix_batch_size = 1`; el 2 es una opción explícita y CREAR
conserva su lote global); BIBLIOTECA agrupa los intentos de la misma canción
y deja las versiones anteriores detrás de un botón. El guard de pico del
master atenúa con `mixer.peak_guard_margin_db` (0,1 dB) cuando el MP3 ya
superó el techo, en vez de descartar una generación entera por un residuo de
centésimas (caso real `72cdc252`, -0,95 dBTP).

**Criterios de aceptación**
- [x] `mode: reestilar | voz` en `AiRemixRequest` (otro valor → 422)
- [x] Modo voz: separa la voz (demucs), genera base SFT instrumental al tempo del tema, la cuadra (`plan_vocal_arrangement`, reserva `mix_tracks`) y mezcla
- [x] Modo voz (2026-12-06): la base es `cover` del instrumental separado con fuerza 0,5 por defecto (manual manda); `key_scale` de la fuente solo si la estimación es fiable y `bpm`/`fase` de la base se miden antes de alinear (si no hay medida, no se estira)
- [x] Modo voz (2026-12-06): si la base cambia de tonalidad, la voz se transpone al tono de la base dentro del límite configurado (tempo intacto); cada variante se publica marcada con `key_match`/`tempo_match`, sin descartarla
- [x] Se guardan mezcla(s) + base(s) + voz; el usuario elige en BIBLIOTECA. Desde 2026-12-07 **todo remix usa 1 copia por defecto** (`generation.remix_batch_size`; el modo voz conserva `vocal_base_batch_size=1`); el lote 2 es una opción explícita y CREAR mantiene su lote global. BIBLIOTECA agrupa los intentos de la misma canción
- [x] Modo voz (2026-12-06, segunda pasada): la tonalidad se mide en el instrumental separado (caída a la mezcla solo si el stem no es fiable), alimenta el cover y la comparación/transposición de la voz, y el resultado muestra semilla y tonalidad de base por variante
- [x] La mesa ofrece VOZ + BASE NUEVA sin letra y sin fuerza (no aplican)
- [x] Rejilla de golpes (2026-12-08): si el groove de la base es una meseta, `detect_beat` mide BPM y fase sobre los ataques y la voz se cuadra con esa medida; sin rejilla fiable o con ratio fuera de rango no se estira y se declaran los BPM reales
- [x] Tonalidad en `full`/`region`/`groups` (2026-12-08): la tonalidad medida de la fuente viaja como `key_scale` solo si es confiable, se reusa entre preview y ejecución y se declara `source_analysis`/`not_detected`
- [x] Cuadre por octava (2026-12-08): si el cociente base/voz cae fuera de ×0,80–×1,25 pero es ×2/÷2 dentro de `octave_match_tolerance` y ambas medidas superan la confianza mínima, la voz no se estira ni se desplaza (no hay nada que corregir): se marca `tempo_match=true` y `tempo_octave` en el resultado y en la ficha, y se declara en los pasos. Una relación ×1,33 o ×1,86 no se fuerza.
- [x] Escalera de octavas en material legato (2026-12-08): cuando la envolvente de una voz separada da varias octavas casi empatadas (caso real: 39,74/79,47/158,94/211,83 BPM con evidencia 1,57/1,58/1,54/1,41), la nitidez de plegado no puede promover una octava más lenta del período elegido (`_is_slower_octave`) y la meseta del RMS no rechaza el pulso si el flujo de ataques sí destaca (`_require_onset_shoulder`). Resultado medido: 158,94 BPM en vez de 79,47, sin consultar el BPM pedido.
- [x] La base del modo voz se verifica contra el BPM objetivo (2026-12-08): cada base descargada se mide (envolvente y rejilla de golpes de respaldo) y se exige ±`tempo_verify_tolerance_bpm` (2 BPM) del BPM pedido o del medido del tema. Si no obedece, se pide otra muestra con semilla nueva hasta `generation.vocal_base_tempo_attempts` (3 = una base y dos reintentos). El detalle vive en `job["vocal_base_tempo"]`; si ninguna obedece se publica la última marcada (`last_marked`) con su medida real, y solo se publican las tomas que cumplen cuando alguna lo hace.
- [x] Piloto real 2026-10-06 (job `15d06c4b`): «Animales muertos» + hardcore 4x4 doble bombo → 2 mezclas 81.4 s, tempo 166.7 bpm (origen 166.25). Oído del usuario pendiente.
- [x] MINUTOS en modo voz (restaurado 2026-10-07, se perdió en el refactor): vacío = dura el tema; elegido (1…`max_duration_seconds` de config) → `duration_seconds` al backend, que pide la base más larga. Aviso honesto: la voz se reparte en trozos, no se estira.

### [R6] [P1] [en código] Glosario documental (lo que el fabricante avala)
**Como** usuario, **quiero** que mis palabras se traduzcan con el vocabulario
del fabricante, **para** que el motor las reconozca.

**Medición 2026-10-06**: guía oficial de captions (5 capas: género,
instrumentos, mood, estilo vocal, tempo feel — cubríamos 3); 400 textos
minados (pop 28, rock 34, hip-hop 17, trap 16…; hardstyle/gabber 0);
encoder Qwen3-Embedding (sin vocabulario cerrado); `use_format=false`
por defecto (el LM inventa en español, pule bien en inglés).

**Criterios de aceptación**
- [x] Catálogo en `backend/style_catalog.json` (NO HARDCODE; test de esquema)
- [x] Capa documental: 17 modificadores nuevos (estilo vocal ×7, tempo feel ×4, épica ×4, instrumentos ×3) con la redacción del fabricante
- [x] 6 agujeros de género cerrados (hardcore, tecno, rap con regex, trap, dembow, chill) + detalles sin género + idempotencia real
- [x] Glosa ES→EN ampliada (susurrada, falsete, lenta, himno, riffs…) con tests
- [x] Auditoría UI 2026-10-06 [R7]: cada chip/mood/género de CREAR, asistente, SUBIR y remix dispara estilo o modificador (test `test_variantes_del_remix_disparan_regla` + `test_moods_de_crear_caen_en_regla`); lo-fi gana a hip hop; tags de voz con vocabulario minado (200 captions), sin coletilla inventada

### [R7] [P0] [verificada] SUBIR no se queda en negro + vocabulario de la UI que el motor reconoce
**Como** usuario, **quiero** pulsar REMIX en SUBIR sin que la pantalla se ponga
en negro, y que cada chip/acción ofrezca palabras que el motor entiende,
**para** no pedir imposibles.

**Raíz del negro (2026-10-06)**: `RemixActions.jsx` perdió su cabecera de
imports en un refactor (sin `React/useState/api/lucide…` → `ReferenceError` al
montar → toda la pestaña SUBIR en negro). Además el menú se montaba siempre
(`open &&` + `box ?? oculto`: `box` nulo reventaba el `style`) y ofrecía
LEGO/EXTRACT/COMPLETE, que exigen `acestep-v15-base` (no instalado).

**Auditoría de vocabulario (2026-10-06, 200 captions del fabricante minados)**:
5 variantes del remix + moods (Melancólico, Luminoso) + textos de género no
disparaban ninguna regla; 16 tags de voz cantada no existían en su
vocabulario (`husky`, `sung vocals`, `brooding`, `happy`… con 0 apariciones).

**Criterios de aceptación**
- [x] Imports restaurados + menú solo cuando `open && box` + LEGO/EXTRACT/COMPLETE ocultos (exigen modelo base)
- [x] 10 VARIANTS reescritas con palabras del catálogo; géneros/moods de CREAR y asistente alineados
- [x] Tags de voz con frecuencias minadas (`female/male vocal`, `whispered`, `rapped`, `choir…ad-libs`); Melancólico + Luminoso en catálogo
- [x] Panel compacto (2026-10-07, «chips falsos y tamaño grande»): los chips viven en UN desplegable AÑADIR (direcciones + catálogo, cada uno con su texto en el tooltip), el consejo es plegable (CONSEJO) y la glosa cabe en una línea; el estilo detectado va inline
- [x] AÑADIR sin filtros (2026-10-07, «has vuelto a eliminar los chips… cuando los chips son reales del modelo son geniales»): se revierten los tres filtros que escondían chips (gate por prompt vacío, los 7 de voz en VOZ + BASE NUEVA y los 7 de voz en CREAR instrumental). El dato `voice` sigue en el catálogo y solo se filtra si el usuario lo pide (memory.md LXXIV)
- [x] Ofertas realistas para el modelo (2026-10-07, «que sea realista lo que me ofrece la app con lo que entiende el modelo»): toda la prosa de chips, captions de estilo y glosa sale del vocabulario del propio modelo (400 captions del fabricante para prosa + `genres_vocab.txt` para géneros); 9 chips, 15 captions y 6 términos de glosa llevaban vocabulario inventado y quedan en 0. Regla hecha test en `backend/test_realism.py`
- [x] Chips de CREAR más pequeños (2026-10-07, «los chips de CREAR deben ser más pequeños»): `h-3.5 px-1.5 text-[8px] leading-none` (antes `h-4 px-2 text-[9px]`) y huecos `gap-1.5`, para que no compitan con el prompt
- [x] Glosario del modelo (2026-10-07, «glosario directo del modelo de estilos y subestilos que entiende el modelo» + «combinar estilos como techno hardcore»): botón GLOSARIO en CREAR, VERSIÓN·CAMBIAR EL ESTILO, TRAMO, REESTILAR, VOZ + BASE y OTRA VERSIÓN (todas las opciones con prompt). Pinta los 29 estilos de Musicia y busca en `genres_vocab.txt` (178.572 entradas), que es la whitelist con la que el motor restringe el campo `genres` (`acestep/constrained_logits_processor.py`); COMBINAR con dos elegidos devuelve solo combinaciones que existen en ese archivo (techno + hardcore → «hardcore techno»; si no existe, no se ofrece). Endpoints `/music/genre_glossary` y `/music/genre_glossary/combine`, regla NO FAKE testada en `backend/test_genre_glossary.py` (todo resultado es una línea literal del archivo)
- [x] Ver y enviar el mismo idioma (2026-10-07, «al revés, los chips deberían ser en inglés también»): los chips muestran y añaden `clause`, la cláusula en inglés literal del catálogo, en CREAR (botones), remix y OTRA VERSIÓN (desplegable AÑADIR); el glosario añade la caption en inglés del estilo. `analyze_prompt` expone `clause` en cada chip; control en `test_prompt_style.test_chip_lleva_su_clausula_en_ingles`
- [x] Estado ELEGIDO (2026-10-07, «que se vea como elegido»): en el glosario, lo que ya está en tu frase se marca ELEGIDO y volver a pulsarlo lo quita (`removeTexto`); el componente recibe `prompt`/`setPrompt`, igual que `VariantChips`
- [x] Variantes en todos los prompts (2026-10-07, «presentes en todos los prompts»): `frontend/src/variants.js` + `components/VariantChips.jsx` se pintan en CREAR, VERSIÓN/TRAMO/REESTILAR/VOZ y OTRA VERSIÓN (antes solo en esta, en español). Los 10 textos están en inglés y pasan `test_realism.test_variantes_del_modelo`: 10/10 en el corpus y 10/10 disparando estilo o modificador. Correcciones del minado: `calm` y `few` no estaban en el corpus; `powerful` disparaba **Voz potente** y `double bass` **Doble bombo**
- [x] AÑADIR de CREAR en lista (2026-10-07, «los chips deben ser pequeños o en una lista»): CREAR usa el mismo `SelectBox AÑADIR` de remix (los botones en línea con cláusulas inglesas largas desbordaban la fila); GLOSARIO al lado y VARIANTES debajo. `memory.md LXXVII`
- [x] El glosario añade el género, no la definición (2026-10-07, «yo solo quiero el género»): cada estilo de Musicia muestra y añade `genre` (una línea literal de `genres_vocab.txt`), nunca la caption completa; el buscador filtra también el catálogo (antes solo se veía con consulta vacía). `catalog_styles` pasa de 26/29 a **28/29** al comprobar la frase completa en vez de palabra a palabra (`hard techno`, `hard house`); solo `uptempo hard dance` cae a su nombre. `memory.md LXXVIII`
- [x] AÑADIR nunca despliega vacío sin explicación (2026-10-07, «en AÑADIR no despliega nada»): si `styleOptions` falla pinta `AÑADIR · SIN DATOS DEL MOTOR` y si no hay sugerencias, `SIN SUGERENCIAS`; el desplegable solo se pinta con opciones reales (19 con prompt vacío, 21 con «techno oscuro en 4x4», 116 ms)
- [x] AÑADIR en español, añade en inglés (2026-10-07, «en el desplegable en español, más sintético, pero que al seleccionar se ponga en inglés»): la opción muestra la etiqueta corta del catálogo (`A toda velocidad`) y el tooltip `Se añade: «a fast tempo with relentless, driving energy»`; al pulsar se añade la cláusula inglesa, que es lo que viaja. Los tres AÑADIR (CREAR, remix, otra versión). `memory.md LXXIX`
- [x] Evidencia: 91/91 unittest backend, 9/9 glosa, lint 0, build `index-B0ijN-oY.js` 367.52 kB (memory.md LXXVI-LXXIX)

### [R8] [P1] [implementada] Géneros, chips y opciones al 100% con el modelo en toda la app
**Como** usuario, **quiero** que los selectores de género, chips y demás opciones de toda la app ofrezcan exactamente lo que el modelo ACE-Step 1.5 entiende, **para** tener disponible en la UI todo el catálogo musical real sin opciones inventadas ni recortes artificiales.

**Decisiones del usuario (2026-10-08, ask_user)**:
- El selector de GÉNERO en CREAR se amplía a los **29 estilos oficiales** del catálogo (`style_catalog.json`), en lugar de los 9 antiguos.
- Al seleccionar un género en CREAR, se añade el nombre directo al prompt para que el backend le componga la caption oficial en inglés que el modelo espera.
- Limpieza de términos fuera de vocabulario en `vocal.js` (`grit` y `belting` fuera; vocabulario 100% verificado contra el corpus).
- Sincronización del asistente `QualityWizard.jsx` con el catálogo real del modelo.

**Criterios de aceptación**
- [x] Selector GÉNERO de `Composer.jsx` con los 29 estilos oficiales del modelo, con etiquetas legibles en español y orden coherente (`frontend/src/genres.js`: 29 `id` = 29 `genre`).
- [x] Al seleccionar género, añade el término al prompt (`item.genre`, línea literal; nunca el `id` en español) y el backend compone la caption oficial en inglés (`style_caption`, vía MEJORAR).
- [x] Descriptores de voz en `frontend/src/vocal.js` 100% verificados contra el corpus de entrenamiento del modelo (sin palabras ausentes como `grit`).
- [x] `backend/test_realism.py` ampliado para auditar también `vocal.js` (`test_vocal_tags_use_only_vocabulary_the_model_uses`).
- [x] `QualityWizard.jsx` alineado con los géneros del modelo (lee `CATALOG_GENRES`; su `prompt` monta `g.genre` + `words`/`extra` que la glosa traduce al inglés).
- [x] Tests de backend pasan, tests de frontend/glosa pasan, ESLint 0 advertencias, build de Vite exitoso.

**2ª auditoría (2026-10-08, «en toda la app el glosario y los chips en unos sitios funcionan y en otros no» + «debes eliminar los términos que no entiende el modelo»; alcance Completo P0–P4)** — `memory.md LXXXIII`:
- [x] Ver ≠ enviar en remix: `RemixActions.jsx` mostraba `ENVÍA: glossPrompt(...)` pero mandaba `prompt.trim()`; hoy los 4 envíos (versión/tramo, reestilar, voz, MEJORAR) glosan con `promptEnviado()`. SUBIR/BIBLIOTECA ya glosaban en el padre.
- [x] `AÑADIR` nunca despliega vacío sin explicación en remix y OTRA VERSIÓN (`SIN DATOS DEL MOTOR` / `SIN SUGERENCIAS`), mismo criterio que CREAR.
- [x] Los 5 `genre` de `genres.js` que no eran línea literal pasan a `gabber`, `hard dance`, `hard house`, `folk`, `orchestral`; control en `test_realism.test_genres_js_only_offers_genres_the_model_can_write` y `test_genres_js_agrees_with_the_backend_catalog` (29 estilos ⇒ mismo género en selector y glosario).
- [x] `catalog_styles()` nunca devuelve `genre: None`: si ninguna clave es línea literal se usa la subfrase más larga del nombre que sí lo es (`uptempo hard dance` → `hard dance`); test `test_genre_glossary.test_ningun_estilo_se_queda_sin_genre`.
- [x] Glosa completa de todos los textos fijos de la UI: `evoluci[oó]n`, `cálido→warm`, `relajado→relaxed`, `textura→texture`, `clara→clear`, `íntimo→intimate`, `banda→full band`, `hard bounce→hard house`; control en `prompt_gloss.test.js` (11 tests) sobre moods de `Composer.jsx` y `words`/`extra` de `QualityWizard.jsx`.
- [x] Bases del prompt de remix (`/audio/remix_prompt`) en inglés y solo con palabras de los captions del modelo, como datos en `prompt_enhancer.py` (`REMIX_BASES` y asociados); el `basis` que se explica al usuario sigue en español. Test `test_realism.test_las_bases_del_remix_son_del_vocabulario_del_modelo`.
- [x] Evidencia: **117/117 backend** + **11/11 glosa** + ESLint 0 + build `index-BFgd1hNJ.js` + API reiniciada con endpoints en vivo (`genre_glossary`, `style_options`, `remix_prompt` con MP3 real). Sin clic en ventana (no hay browser tooling): TESTER PASS con ese límite declarado.

# Correcciones autorizadas 2026-10-12 — B1/B2 (diagnóstico XCIII)

El usuario solicita «hazlo» tras la revisión de memoria/logs y añade que los estilos no parecen lo pedido. B1/B2 corrigen los contratos existentes de biblioteca e historial; el tratamiento musical se diagnostica y se acuerda con el usuario antes de cambiar el diseño.

- **B1 — Borrado con archivo ocupado**: un MP3 ocupado por otro proceso devuelve un conflicto HTTP con explicación real en el borrado individual, sin excepción ASGI/500 ni éxito falso. El borrado múltiple continúa con los archivos disponibles y declara los ocupados por separado; conserva sus fichas y no anuncia que los borró. El reproductor de Musicia libera el archivo seleccionado antes de solicitar su borrado. Verificar con un bloqueo Windows real sobre un MP3 de prueba y una petición real a la API, además de las pruebas de regresión.
- **B2 — Historial del modo voz**: todo resultado terminal de remix (incluido el retorno anticipado del modo voz) se persiste por el camino común. Verificar que una ejecución real de voz termina y que su job existe con estado final en `job_history.json`; cubrir el retorno anticipado con una regresión automatizada. No cambiar SFT, batch ni duraciones elegidas.
- **Regresión encontrada durante la prueba real B2**: un nombre que alcanza `generation.max_slug_chars` no puede perder el ordinal de desambiguación al añadir ` (2)`, ` (3)`; debe reservar sitio dentro de ese límite, sin pisar archivos y sin repetir el mismo candidato hasta el error 409. El máximo de intentos se declara en configuración. Verificar nombres largos con archivos reales temporales y repetir el remix de dos variantes que falló.
- **Estilos/conservación**: contrastar el prompt original, las reglas del catálogo y el payload al motor. No presentar género sustituto como equivalente demostrado ni éxito técnico como fidelidad musical. La corrección del envío está verificada; la interpretación y transformación integral de la canción pertenece a R9, sin convertir ejemplos de voz/guitarra en alcance separado.
- **Corrección de fidelidad existente (recordatorio del usuario: NO HARDCODING y lenguaje del modelo)**: conservar los géneros literales pedidos y añadir descripciones sin introducir géneros vecinos. Las reglas lingüísticas y restricciones viven como datos del catálogo. Coincidencias negadas o contenidas en una frase más específica no añaden estilos/detalles positivos; una mezcla explícita con ocurrencias independientes sigue funcionando. La glosa no convierte frenchcore en hard dance ni jungle en breakbeat. Las descripciones que contradigan una exclusión explícita del usuario se omiten; no se inventa un reemplazo. Géneros añadidos y prosa siguen verificados con vocabulario/captions locales. La conservación específica de guitarra original queda pendiente de acordar un tratamiento posible con los modelos ya instalados.
- **Plan de verificación**: tests de regresión backend/frontend, lint y build, revisión independiente y verificación real con evidencia en `memory.md`. No instalar dependencias/modelos ni modificar programas ajenos.

**Estado de las correcciones**: PASS técnico del tester y APPROVE del reviewer, evidencia real en `memory.md XCIV`. B1/B2 y colisiones de nombres verificadas; cumplimiento musical de oído no verificado.

## [R10] Fidelidad del prompt en CREAR y REMIX — corrección autorizada

Autorización 2026-10-12: corregir el prompting e implementar R9 con autodetección de audio electrónico. Se retiran las recetas automáticas y las glosas parciales que desvirtúan el contexto. Sugerencias voluntarias conservadas; una adaptación semántica no verificada no se presenta como comprensión universal. La fuente se clasifica mediante análisis real, con desconocido/mixto y revisión manual disponibles; no se traduce la clasificación en órdenes musicales nuevas.

Petición 2026-10-12: antes de decidir el plan, revisar las cosas que la app añade sin pedirlas; el usuario aclara expresamente «no solo en remix, al crear también». Rige para todos los recorridos de generación, no para un ejemplo de instrumento concreto.

**Estado real**: las correcciones de XCIV evitaron determinadas sustituciones de género y coincidencias, pero no eliminaron la expansión musical automática. Ejecución local de `style_caption` documentada en `logs/prompt-audit-20261012.json`: «batería suave al fondo» añade batería protagonista; «bajo potente, sin voz» enviado directamente al backend añade voz principal potente y luego instrumental. En el recorrido con glosa de la UI este segundo caso sí filtra la voz potente: no confundir ambas entradas. El tester ejecutó Node y Python para el recorrido completo (`logs/prompt-audit-tester-20261012.json`): los cuatro previews cambian al pasar por backend y la batería al fondo sigue convertida en protagonista. CREAR y REMIX llaman esta función después de la glosa que muestra la UI. El vocabulario del modelo no demuestra equivalencia semántica ni aprobación del usuario.

**Contrato autorizado de R10** (la propuesta original fue aprobada en XCVIII; los criterios abiertos se completan en el cierre correctivo CII):
- Mantener texto original, intención y restricciones; adaptar al idioma/formato del motor sin introducir instrumentos, protagonismo, carácter, patrones rítmicos o estilos adicionales. La glosa de palabras actual no equivale a interpretar el prompt completo.
- Las sugerencias creativas son optativas y revisables; una selección explícita en la UI forma parte de la petición. Detectar un género o un adjetivo no autoriza a insertar una receta musical.
- Mostrar el prompt y los parámetros efectivos del motor en ambos modos, con procedencia de texto, selección y configuración; el servidor no añade otra expansión oculta después de la vista previa.
- Resolver contradicciones entre texto y controles de voz/BPM/estructura antes de generar; distinguir omisión de letra, deseo de instrumental y conservación de la voz original. No cambiar los valores SFT/batch/thinking/use_format aprobados para tratar de compensar el fallo.
- No vender regex, catálogos ni traducción como un planificador semántico universal. La vía concreta de adaptación fiel del idioma sigue pendiente de acordar y validar con el modelo local, sin instalar dependencias o modelos.
- Verificar el envío real de CREAR y REMIX, casos de contexto/negación y preview frente a payload; evaluar audio A/B por separado. Un MP3 válido o un término presente en el corpus no certifican cumplimiento artístico.

**Cerrado 2026-10-12 (nocturna)**: la corrección ya estaba en el código desde XCVIII (`style_caption` identidad, `glossPrompt` identidad, MEJORAR como borrador fiel con BPM explícito declarado) y esta sesión la **verificó con auditoría viva** en todas las rutas (CREAR/MEJORAR/remix/otra versión): `logs/prompt-fidelity-audit-20261012-213935.json` PASS, test de payload `test_payload_de_crear_conserva_el_prompt_literal`, suite 164/164. Contrato cumplido: texto literal, sugerencias optativas visibles (chips/glosario añaden solo texto mostrado), preview = payload, procedencia y conflictos (BPM) declarados. La obediencia artística final la decide el oído del usuario.

El cierre anterior del 2026-10-12 es una declaración histórica limitada por la auditoría CI: no probaba todos los conflictos ni preview React/envío real. R10 queda en corrección hasta el nuevo PASS integral del tester y APPROVE del reviewer; no basta con cambiar el estado escrito.

## [R9] REMIX integral y fidelidad general del prompt — implementada, cierre técnico reabierto por auditoría CI

El usuario aclara que conservar voz/guitarra era solo un ejemplo; quiere un remix real más versátil respecto al modelo y la calidad de las creaciones. Se retira la propuesta de convertir ese ejemplo en una función específica. No se aprobó ninguna descarga.

- Usar el audio original como material del remix y distinguir qué se conserva, transforma o rehace según la intención completa del prompt.
- Contrastar cada operación con capacidades efectivas del modelo local; no ofrecer éxito falso para operaciones incompatibles.
- Prompts y parámetros en lenguaje/contratos del modelo, sin sustituir géneros ni añadir decisiones musicales ajenas al usuario; valores como configuración/datos.
- Calidad verificable mediante archivos válidos, revisión de defectos técnicos, trazabilidad de petición/operación/resultado y escucha comparada del usuario.
- Criterios de aceptación y límites en `spec/06-REMIX-INTEGRAL.md` (aprobado por el usuario). **Estado 2026-10-12**: implementada; tester PASS con 8 sondas reales (cover/repaint/grupos/dsp/análisis/recuperación sobre GPU) y reviewer APPROVE; hallazgos corregidos (hashlib en Python 3.10, declaración de normalización del repaint). Evidencia `memory.md` XCIX. Falta el veredicto de oído del usuario.

## Cierre correctivo R9/R10 — autorizado 2026-10-13, en curso

El usuario solicita «HAZLO» tras la auditoría CI. Autoriza completar sus criterios técnicos pendientes y actualizar los Markdown; no supone autorización para instalar dependencias/modelos ni cambiar SFT/50/9/batch2/thinking/use_format. El cierre anterior queda limitado por los hallazgos de `logs/auditoria-plan-20261013.md` hasta obtener nuevo PASS + APPROVE.

- [ ] Comparador original/variantes con posición e intervalo compartidos, conmutación A/B y teclado; nunca reproducción simultánea inadvertida.
- [ ] Selección regional única: onda, campos numéricos, remonte del ámbito y payload coinciden; límites y normalización/modo agresivo visibles.
- [ ] Conflictos explícitos de BPM/voz/estructura validados antes de llamar al motor, sin reescribir la intención; error que permite corregir texto o selección. No presentar esta comprobación como comprensión semántica universal.
- [ ] Vista previa calculada por el backend con los mismos contratos/defaults que la ejecución; mostrar parámetros efectivos registrados, procedencia y diferencias de operaciones deterministas.
- [ ] Acceso equivalente al flujo de voz original + base nueva, incluidos minutos; herramientas de prompt (glosario, AÑADIR, variantes y mejorador optativo) y controles efectivos también en acompañamiento nuevo.
- [ ] Procedencia de clasificación manual/análisis persistida y semillas reales de variantes trazables, sin inventar valores desconocidos.
- [ ] Sondas reales de UI SUBIR/BIBLIOTECA en 1400×900 y 1080×700, preview/envío, comparación/selección/solo/teclado, cancelación y recuperación; conservar evidencia y declarar límites musicales.
- [ ] Markdown vigentes sincronizados, historia preservada en memory; lint/build/regresión verdes, tester PASS y reviewer APPROVE de archivos completos.

### Corrección UI y bloqueo de conversión — petición 2026-10-13

Corrección del recorrido existente, autorizada por la petición actual y CII; conserva el desplegable QUÉ HACER solicitado en CXII y el perfil SFT/50/9/batch2, sin instalaciones.

- [x] La acción elegida muestra su formulario y opera sobre la fuente seleccionada; errores reales visibles y controles bloqueados durante una operación incompatible. Ventana servida y probada en 1400×900 y 1080×700, con capturas.
- [x] La fase Decoding se muestra como conversión sin presentar el 0,8 fijo del motor como progreso medido. No confundir carga/offload/encode VAE con decode. Comprobado en DOM/API durante una ejecución real, además del contrato automatizado.
- [x] El fallback del VAE a CPU usa la política de dtype CPU del motor y restaura dispositivo y dtype originales incluso si falla; corrección local reproducible del vendor ignorado en Git.
- [x] El recorrido afectado llega a estado terminal y produce dos variantes con tamaño y duración positivos, sin cambiar el perfil aprobado. Lint/build/regresión, PASS del tester y APPROVE del reviewer con evidencia en memory CXVII.

**Cerradas estas dos correcciones, 2026-10-13**: remix de grupos de 66,952 s, fallback CPU con 0,15 GB libres, dos MP3 válidos y finitos; CREAR tras actualizar solo API, dos MP3 de 30 s, preview=ejecución y conversión real sin porcentaje en DOM/API. La PNG de conversión de CREAR muestra el contexto del viewport, no la frase situada debajo; no usarla como evidencia fotográfica de esa frase. Los criterios abiertos del cierre integral R9/R10 anterior permanecen abiertos y la escucha artística corresponde al usuario.

### Auditoría funcional y visual de UI — petición 2026-10-13

El usuario solicita revisar que las funciones sean correctas y se vean bien. Dentro del cierre correctivo CII se corrigen defectos de la interfaz existente, conservando sus valores, tokens, formularios y perfil musical. El usuario autoriza explícitamente «Mostrar progreso y resultado antes de la cola (recomendado)»; el resto de decisiones de reorganización visual requiere acuerdo aparte.

- [ ] La cascada CSS respeta las utilidades de espaciado y tamaño ya declaradas: `px`/`py` de navegación, cabecera y contenido; botones `h-8`/`h-7`. Verificar estilos calculados y capturas antes/después en las dimensiones de Electron, sin desborde horizontal.
- [ ] El reloj de CREAR muestra minutos y dos dígitos enteros de segundos, sin fracciones, incluso cuando el sondeo devuelve `elapsed_seconds` decimal.
- [ ] En CREAR, el progreso aparece después del formulario. El 2026-10-16 el usuario quita la cola de trabajos y el reproductor del resultado: la pista terminada se escucha en BIBLIOTECA. Conservar el preview técnico como desplegable y los controles de generación.
- [x] La cola de CREAR no lista trabajos antiguos. Esos MP3, si existen, están en BIBLIOTECA. Decisión del usuario el 2026-10-16.
- [ ] Las subidas se actualizan en SUBIR y MEZCLA sin pulsar ACTUALIZAR. Las altas, borrados y renombrados invalidan las listas afectadas, incluso cuando cambia un fichero antiguo.
- [ ] MEZCLA distingue cada pista por origen y nombre; una mezcla alineada requiere el plan vigente de la pareja seleccionada, y durante su ejecución los controles de esa pareja quedan bloqueados.
- [ ] La subida se puede iniciar con teclado y los reproductores de la aplicación evitan reproducción simultánea inadvertida.
- [ ] Archivos completos revisados; lint/build verdes y evidencia independiente del tester y reviewer registrada en memory antes de declarar el cierre de esta auditoría.

## [R11] BPM por pistas, revisión de separación y remix más largo — propuesta 2026-10-14

**Corrección de entrega autorizada, 2026-10-15**: tras la auditoría CXLIX el usuario exige «PUES ARREGLALO». Completar el lote interrumpido usando sus dos WAV descargados y metadatos reales del motor, con la petición de 240 s intacta. El posprocesado y la publicación siguen el recorrido productivo existente; se conserva un recibo verificable del lote descargado para recuperarlo explícitamente sin otra inferencia. Se validan identidad de fuente/petición/tarea, parámetros, huellas, cantidad y duración de archivos; se rechazan material alterado, cancelaciones y trabajos ya publicados. La reparación operativa se ejecuta con los servicios detenidos y copia previa del historial, sin pisar trabajos ajenos. SALIR sigue apagando los servicios; Q1 sigue marcando los trabajos interrumpidos y no se reanudan automáticamente. Verificar dos MP3 finales de 240 s, sus fichas, semillas reales y exposición en biblioteca/API, regresión, lint/build, PASS del tester y APPROVE del reviewer antes de cerrar esta corrección. No cierra B6/B7 ni certifica el estilo musical.

**Corrección de entrega verificada, 2026-10-15 (memory CL)**: el trabajo `50423b230ae1438faa5d79d0ac36f19d` terminó sin otra inferencia y publicó `Animales muertos-remix (3).mp3` y `(4).mp3`, ambas de 240 s, con semillas reales 3813600975/784866797 y fichas fieles a la petición original. Fuente, archivos anteriores y otros trabajos conservados. ffprobe/pydub, biblioteca/descargas HTTP y reproducción real Electron PASS; lint/build verdes, 258/258 backend y 49/49 frontend. Tester PASS y reviewer APPROVE, evidencia en `logs/remix-delivery-repair-20261015/`. El cierre corresponde a recuperación, entrega y duración: B6/B7 y R9/R10 siguen abiertos; una variante mide 42,90 BPM y la otra carece de medida fiable, sin atribuirles el 170 pedido.

**Corrección de tempo y golpe en Por pistas, autorizada el 2026-10-15**: el usuario exige que el remix cumpla lo pedido, sin hardcode. Por pistas con BPM pedido mide la mezcla y exige la confianza mínima antes de estirar. Si la lectura cae fuera de `tempo_verify_tolerance_bpm`, un solo atempo local, sin cambio de tono, recalcula la duración natural y el objetivo, y se vuelve a medir antes de ampliar. Sin duración pedida, el resultado es la mezcla ajustada. Si la mezcla ajustada supera la duración pedida, se dice el mínimo y no se recorta. Si ya cae dentro, no se estira. En la exportación se vuelve a medir y se aplica la misma tolerancia que en canción completa. Un groove incierto no se publica tal cual ni recibe el BPM pedido. Si el bombo nuevo y el original se pueden medir, se cuadran en tempo y en fase y la mezcla se vuelve a medir con el mismo corte; si sigue incierta, no se publica. Si al repetir el tramo elegido la canción larga vuelve a quedar incierta, se repite la canción entera, se vuelve a medir con el mismo corte y, si sigue incierta, no se publica. El detector no consulta ese BPM: si el ancla es el compás, solo puede sustituirlo un período sostenido de la mitad o del cuarto, y solo cuando la potencia del flujo de ataques supera a la del ancla por `groove_onset_spectrum_ratio`. Una meseta y un tren de pulsos sin ataque más rápido se quedan. Si varias pistas se transforman con la misma ganancia, la mezcla usa una sola base (la generación menos la voz nueva, si se conserva, y menos lo quitado) para no perder el golpe que el separador archivó fuera de su grupo. Ganancias distintas siguen por stem. No se reescribe la frase visible ni se sintetiza un bombo. No cierra B6/B7 ni R9/R10.

**Petición del usuario**: revisar memoria y estado del código; poder modificar BPM en remix al separar por pistas, revisar esa separación y poder elegir una canción más larga que la original. **Plan autorizado**: el usuario elige BPM común para todas las pistas y repetir/reorganizar partes con transiciones; «continua» autoriza ejecutar el plan comunicado. Estado: **implementación verificada técnicamente** el 2026-10-14 (PASS del tester + APPROVE del reviewer, memory CXXXI); **alcance rectificado el 2026-10-14 (memory CXXXII)**: esa verificación usó un recorte preparado y no cubre el uso general. No sustituye los criterios abiertos R9/R10 ni la escucha artística del usuario.

- [x] El control de BPM común funciona en Por pistas también cuando se conservan o quitan grupos. Aplica un cambio de tempo sincronizado sin cambiar el tono y declara el procesamiento de las grabaciones conservadas; medición original revisable cuando sea incierta. No basta con retirar el rechazo actual: comprobar alineación, duración resultante y tempo medido, sin afirmar que el BPM pedido al motor demuestra el BPM del audio. *(Rectificado el 2026-10-14, memory CXXXII: la comprobación se hizo con un recorte y el BPM original a mano. En uso general el control queda condicionado a que la medición automática acierte la octava, y en canción completa el BPM pedido no se cumple; ver **B6**.)*
- [x] Revisar los cuatro grupos reales de Demucs: voz, batería, bajo y acompañamiento restante; archivos válidos, muestras finitas, duración/frecuencia coherentes con la fuente, preescucha SOLO y recombinación. La calidad de aislamiento requiere escucha; no presentar instrumentos adicionales como pistas separadas. Considerar identidad de fuente y parámetros de separación al reutilizar material.
- [x] Ofrecer duración objetivo en minutos y segundos para canción completa y Por pistas mediante repetición de material con fundidos y una timeline verificable. Se reutiliza el tema o la parte elegida con la misma edición para todas las pistas. Cover conserva la longitud de su fuente: la ampliación es una operación posterior explícita, sin silencio añadido como música. La generación de continuación mediante repaint queda fuera del método elegido.
- [x] Los grupos conservados se reutilizan con el mismo cambio común de tempo y arreglo por repetición; declarar estas operaciones, sin atribuir voz nueva ni continuación generada a «conservar».
- [x] Preview, ejecución, ficha e historial distinguen duración original/final, tempo original/objetivo/medido y operaciones realizadas. Límites y transiciones proceden de configuración; no modificar el perfil SFT/50/9/batch2 ni instalar dependencias/modelos.
- [x] Verificación real del recorrido aprobado en API y Electron, lint/build/regresión, PASS del tester y APPROVE del reviewer de archivos completos, con evidencia en memory.md. La auditoría previa del código y de artefactos existentes no acredita una separación nueva ni la nueva funcionalidad.

**Cierre técnico R11, 2026-10-14 (memory CXXXI)**: PASS del tester y APPROVE del reviewer registrados en `logs/remix-r11-tester-verdict-20261014.json`, con lint 0, build 0, 203/203 backend y 42/42 frontend. Comprobado en primera mano contra los artefactos: cinco MP3 de 90,000 s y 2.161.196 bytes (`prueba-r11-mixto-1c43627e*`, `prueba-r11-completo-07464782*`, `prueba-r11-fuente-2ed3bb04-remix.mp3`), fichas con `timeline` (duración original/natural/final, `tempo_ratio`, `method: repeat_crossfade`, `tempo_method` `common_pcm_atempo`/`engine_conditioning`), semillas reales 42/2942175228 (mixto) y 42/396917302 (completo) y `bpm_measured` medido aparte del pedido. Límites vigentes: el BPM pedido al motor no acredita el BPM de sus partes nuevas, la calidad de aislamiento y la adecuación musical requieren escucha del usuario, y R9/R10, Q2 y la cancelación integral siguen abiertos.

**Rectificación del alcance R11, 2026-10-14 (memory CXXXII)**: la reproducción directa del recorrido por el agente principal, con los **dos audios reales del usuario y sin tocar código**, corrige lo anterior: (1) `f6fc62fe-Arroja la bomba.mp3` mide 363,64 BPM con confianza 0,101 y el BPM común se rechaza con 422 «No hay un BPM original fiable»; el pico más fuerte de esa pista es 120 BPM (0,4122) y la regla de octava elige un pico más débil (352,9 con 0,3964); (2) `Animales muertos.mp3` (81,4 s, 166,25 BPM) con BPM común 199 y 60 s se rechaza con «La duración objetivo debe ser igual o mayor que la canción al tempo elegido», sin decir que el mínimo son 68 s; (3) un MP3 generado a 199 BPM se mide como 99,2 (PEDÍA 199 · SALIÓ 99); (4) en canción completa el BPM pedido 199 salió medido 104,7 y 250,5, es decir no se cumple. Sí funciona cuando el BPM original se escribe a mano: trabajo real de «Por pistas» con todo en conservar y BPM común 199 → MP3 de 90,000 s y 198,5 BPM medidos. El defecto queda abierto como **B6** en `spec/03-PENDIENTES.md`; su arreglo requiere plan aprobado.

## [B6] BPM efectivo en remix — corrección autorizada 2026-10-14

El usuario pide «continua» tras CXXXII y aprueba explícitamente «Sí, ajustar el audio para cumplir el BPM»: en **Canción completa**, medir cada variante y ajustar después su tempo con DSP local sin cambiar el tono. La duración natural cambia y una duración mayor se completa con las repeticiones ya autorizadas. Agotadas las muestras, una variante sin pulso no se publica; si otra midió, se publica esa. Si ninguna mide, el error del detector para el trabajo. Un BPM medido fuera de tolerancia detiene el lote. Se conservan SFT/50/guidance9/batch2, dependencias y métodos de ampliación. No se amplía esta decisión al repaint regional: su BPM sigue siendo condicionamiento del motor y se indica como orientativo.

Plan: corregir la elección de octava sin escoger picos no armónicos por ser más rápidos; precargar la medición revisable en Por pistas respetando ediciones manuales; informar del mínimo de duración; medir y ajustar cada variante full antes de ampliar/exportar; ejecutar regresión y recorridos API/Electron/audio con reviewer y tester independientes.

**Continuación correctiva 2026-10-22, «siempre estamos con lo mismo»**: el caso real AAAM (`f13cab…`) mide 170,21 BPM en la base y 85,11 al final, aunque el mismo final sostiene un candidato de 170,21 y el análisis independiente lo encuentra a lo largo de la ampliación. En el rescate por ataques de un ancla de compás, primero se exigen las subdivisiones sustentadas /2 o /4 y la potencia de ataque configurada; entre las que pasan, se priorizan las de evidencia sostenida cercana al máximo de esos candidatos mediante `groove_octave_score_ratio`. La potencia desempata dentro de ese conjunto. El ancla no determina ese máximo: un golpe puede ser menos periódico que el compás. No se consulta el BPM pedido, no se bajan cortes y no se cambia el audio ni la política de entrega. Si la selección corregida no supera el corte de prominencia final, sigue siendo una medición incierta: Por pistas aplica R17 con la medida de la base verificada y su aviso; no se acredita el BPM del final. Regresión: reproducir fallo antes del cambio, conservar la base, comprobar el final de 180 s y archivos reales anteriores, conservar rechazo de tempo verdaderamente distinto y de pulso incierto; lint/build, PASS del tester y APPROVE del reviewer antes de cerrar esta corrección.

**Continuación correctiva CXXXIV**: el usuario exige «no… arréglalo» tras el FAIL full de CXXXIII. La comprobación independiente de ataques acredita que atempo aplica su relación temporal; el detector RMS de un solo período cambia su estimación al procesar la textura. Se corrige la medición contrastando varios períodos alrededor del pulso previamente elegido, con parámetros en configuración y medición sin conocer el BPM pedido. Se conserva la selección de octava sustentada, la tolerancia y el ajuste único desde el WAV original. La propuesta de tres recalibraciones no se interpreta como aprobada ni se implementa.

**Corrección de unión de partes, continuación «sigue»**: el oráculo PCM demuestra que el solape restaba 0,1 s a cada parte y desplazaba el pulso un tercio de golpe en cada repetición. Al ampliar con BPM elegido, las copias deben compartir la fase de la cola y avanzar un número entero de golpes; se usa una subparte dentro del intervalo elegido, sin añadir material de fuera. El BPM de ese reloj procede de la medición independiente después del DSP en full y del tempo común parametrizado en groups. Se registran intervalo solicitado/efectivo, BPM y procedencia del reloj, fundido y golpes por copia; la UI explica el ajuste al pulso. Si no cabe una parte útil según configuración, se muestra el error. Esta corrección concreta el contrato existente de BPM común y repetición con transiciones; no cambia el texto ni los límites elegidos por el usuario, y no introduce iteraciones de tempo.

- [ ] Detectar groove sobre los dos originales reales sin priorizar un lag no armónico más corto; conservar pruebas de tempo/fase/alineación. No usar el BPM objetivo para convertir una medición fallida en éxito.
- [ ] Por pistas muestra el BPM original medido editable, su incertidumbre y los errores. La medición automática no pisa una edición manual ni datos de otra fuente; preview/envío distinguen la procedencia. El cambio común sigue sincronizado y sin cambio de tono.
- [ ] La duración solicitada inferior a la natural devuelve el mínimo concreto. UI muestra el mínimo calculable; full con BPM declara que su duración natural y ajuste solo se conocen tras generar.
- [ ] Cada variante full con BPM se mide antes del ajuste, se procesa por DSP sin cambio de tono y se mide después. Si antes del ajuste esa variante no tiene un pulso usable, se pide otra muestra, acotada por `full_groove_retries`; el lote principal sigue en 2. Agotadas las muestras, esa variante no se publica. Si otra variante de la canción completa tiene un pulso medible, se publica esa y el trabajo dice cuál quedó fuera. Si ninguna se puede medir, el trabajo falla con el error del detector y no se publica nada. Un BPM medido fuera de tolerancia sigue parando todo el lote y no pide otra generación. Repeticiones y transiciones se mapean a la timeline efectiva de esa variante; no se recorta o rellena con silencio una salida que exceda la duración solicitada.
- [ ] Preview, trabajo, fichas e historial declaran condicionamiento del motor y DSP posterior, valores pendientes, mediciones originales/resultantes, relación aplicada y duración por variante. Las semillas y parámetros efectivos del motor mantienen su trazabilidad.
- [ ] Lint/build/regresión verdes, recorrido real Por pistas y full con dos variantes, audios existentes/positivos/finitos, UI servida en las dos resoluciones y veredictos PASS del tester + APPROVE del reviewer con evidencia en memory. El BPM detectado sigue siendo una estimación revisable; la escucha artística no se sustituye por el PASS técnico.

**Muestra sin pulso, continuación «soluciona lo que falte»**: la segunda variante del trabajo 3b531144 no tiene un máximo de autocorrelación. La energía y el flujo caen de forma lisa, y el retardo más rápido queda por encima de cualquier retardo interior. No se baja el corte 0,5 ni se le asigna el BPM pedido. Antes del ajuste, si la medición dice que no hay pulso usable, se archiva ese audio y se pide una sola muestra nueva de esa variante. Una meseta de autocorrelación, en la que el máximo no destaca sobre el tempo de al lado, cuenta como pulso no usable: estirarla no cumple el BPM. Si el ajuste deja el audio demasiado corto para volver a medirlo, tampoco se publica: se pide otra muestra. El máximo son las generaciones extra de `full_groove_retries`. Cada muestra se mide sola. Agotadas las muestras de una variante de canción completa, esa variante queda fuera. Si otra variante sí tiene pulso, se publica y el trabajo dice que la otra no se publicó. Si ninguna se puede comprobar, el trabajo falla con el error del detector y no se publica nada. Un BPM medido fuera de la tolerancia de 2 detiene el lote entero y no pide otra generación. Por pistas no entra en esta regla.

Estado: **EN CURSO**, sin veredicto final todavía. El 2026-10-15 la sonda de semilla 42 sigue en FAIL: la primera variante de un trabajo llegó a 199,17 BPM en 90 s y no se publicó porque la segunda no tiene un pulso medible. Ver memory CXXXVI. La generación extra de una variante sin pulso está en el código y en las pruebas de contrato; todavía no hay una sonda nueva que publique las dos variantes. El mismo día, Por pistas con BPM pedido pasa a medirse y a comprobarse con la misma tolerancia (memory CLI). Eso no cierra esta historia: falta la sonda full con las dos variantes publicadas. El 2026-10-16 el usuario aprueba, solo en canción completa, publicar la variante que mide el pulso y dejar fuera la que no, con el mismo corte de 1,25. Si ninguna mide, no se publica nada. Un BPM medido fuera de 2 sigue parando el lote. Eso tampoco cierra la historia: falta la sonda en la que las dos variantes quedan dentro de 2 BPM y se publican.

## [R12] Texto por pista al transformar — aprobado 2026-10-15

**Estado sincronizado 2026-11-11:** implementado; el contrato inicial se amplía con B9b a selección explícita y herencia por papel. Hay recorridos reales de campos por pista/prompt efectivo el 22/10 y el 26/10 (`logs/fix-review-20261026/ui-run-02/result.json`). Las casillas siguientes conservan el contrato original; esa evidencia no aprueba aislamiento ni fidelidad musical de transformaciones.

**Como** usuario, **quiero** que al poner una pista en transformar aparezca su texto y el glosario escriba ahí, **para** juntar esos textos en la frase que se envía.

**Decisión**: un campo por pista en transformar. El glosario de esa pista escribe en su campo. Al lanzar, los textos no vacíos se juntan en una caption `A track with … · …`. Una pista vacía no añade términos y no se inventa un bombo. Rehacer la canción y cambiar un trozo siguen con el cuadro único.

- [ ] Cada pista en transformar muestra su campo y su glosario. La frase junta se ve antes de REMIX y es la que viaja en el prompt.
- [ ] Una pista vacía no aporta texto. El mismo término en dos pistas queda una vez.
- [ ] Rehacer la canción y cambiar un trozo no cambian su cuadro.

## [R13] IDENTIFY en SUBIR — pedido 2026-10-15

**Estado sincronizado 2026-11-11:** implementado en `Uploads.jsx` y análisis local, con comprobaciones de glosario/texto/build en memory CXLVI; esa entrada no ejecutó el botón sobre una canción. No se declara este recorrido verificado E2E por existir el código; la auditoría actual registrará su cobertura real.

**Como** usuario, **quiero** un botón IDENTIFY al lado de REMIX en cada subida, **para** que el modelo escuche el audio y devuelva el género si es una línea de su glosario.

**Decisión (2026-11-16)**: se analiza la canción entera hasta `source_analysis.max_seconds` (240 s por defecto); si el tema es más largo, se toma el centro. Sustituye a los 30 s fijos del 2026-10-15, que describían un fragmento y no el tema (medido: 189 s de audio, `duration: 30` y caption de «breakbeat funky»). El resultado solo se muestra. No entra en la frase del remix. Si el texto del modelo no es una línea entera del glosario, se dice y no se inventa otro.

- [ ] En cada fila de SUBIR, IDENTIFY está al lado de REMIX.
- [ ] La llamada es el análisis local ya existente. El género mostrado es `glossary_genre`, una línea literal.
- [ ] Un texto ajeno se enseña como fuera del glosario. El botón no escribe el prompt.

## [R14] El estilo se envía en inglés — pedido 2026-10-16

**Como** usuario, **quiero** que el texto de estilo, venga en el idioma que venga, se vea y se envíe en inglés, **para** que el motor reciba una caption que pueda seguir.

**Decisión**: solo el estilo. La letra cantada se queda como está escrita. El modelo local es `facebook/nllb-200-distilled-600M`, en CPU, en el Python del motor. No se usa el LM 0.6B ni se enciende `use_format`. El cuadro sigue en el idioma escrito. «Se envía» y el payload usan la misma función. Si el idioma no está en el mapa o el traductor falla, no sale el texto sin traducir. Una caption ya inglesa no se reescribe. Esto no cierra R9, R10, B6 ni B7, ni sustituye la escucha.

- [x] «Batería suave al fondo» y «A track with gabber hardcore · kicks potentes con bounce» salen en inglés, sin «potentes», y una segunda llamada devuelve lo mismo. Medido antes de la corrección, el 2026-10-16: «Soft battery at the bottom» y «A track with gabber hardcore · kicks powerful with bounce».
- [x] Si el origen dice «batería» o «baterías» y el inglés dice battery o batteries, queda drums. Si dice «bombo», «bombos» o «doble bombo» y el inglés dice bumper, bumpers o double bumper, queda kick, kicks o double kick. El fichero es `backend/style_term_fixes.json`. Una caption ya inglesa, incluida «a car battery», no se toca y no carga el modelo. Si el fichero falta o no se lee, no se envía el estilo. Medido 2026-10-16: «Soft drums at the bottom» y «4x4 hardcore with double kick». Tester PASS y reviewer APPROVE en memory.md CLVII.
- [x] En CREAR, el ánimo elegido añade su cláusula de `style_catalog.json` a la misma caption y se ve en «Se envía». Tranquilo y Chill no añaden «a slow, laid-back tempo» si el BPM está puesto. No se envía el párrafo ambient ni «driving drums as the lead». Esto no cierra B7. Bundle `index-C_jpjCgM.js`. La ventana no se ha pulsado.
- [x] «gabber», «A track with gabber hardcore», «Original prompt», «120 bpm» y «medieval flutes» se quedan igual y no cargan el modelo.
- [x] Una caption inglesa con préstamos musicales no se reescribe (2026-11-16): «staccato» es italiano y el fallback por palabra reescribía la descripción entera («staccato chords» → «detached chords», mayúsculas perdidas). El fallback por palabra queda para etiquetas sueltas y solo para el idioma español, que es el único con correcciones verificadas. Regresión en `test_style_translation.test_english_description_with_musical_loanwords_is_not_rewritten`.
- [x] La letra de una petición con voz sigue igual. El preview y el payload llevan el mismo inglés. «120 bpm» con el control en 140 sigue en 422.
- [x] CREAR, remix, conservar voz y acompañamiento muestran esa frase antes de enviar. El bundle servido es `index-CtsKExfA.js`. La ventana no se ha pulsado en esta sesión.

## [R15] El progreso abre la salida real — pedido 2026-10-16

**Como** usuario, **quiero** pulsar el progreso de arriba y ver la salida y el error reales, **para** saber qué está haciendo el proceso.

**Decisión**: la frase corta del progreso se queda. El clic abre un panel con el final de `logs/acestep-api.log`, `logs/acestep-api.err.log` y `logs/musicia-api.err.log`. El largo y las rutas salen de `process_logs`. Un camino fuera de `logs/` no se lee. El nombre del remix queda en la fila del botón REMIX, no solo dentro de avanzados.

- [x] Con un trabajo en curso, el progreso de arriba es un botón. El panel muestra el texto de esos tres ficheros y se actualiza mientras sigue abierto. El bundle es `index-D9i2yOj7.js`. La ventana no se ha pulsado.
- [x] Un fichero ausente se dice. No se inventan líneas. Una ruta fuera de `logs/` lanza el error que la ruta convierte en 422. `test_process_logs`, 4 OK.
- [x] Un reinicio no borra lo que el panel enseñaba: cada stream lleva también la copia rotada (`<fichero>.bak`, la que `ensure_local.ps1` escribe al arrancar un proceso) debajo del vivo, con su propio COPIAR. `test_process_logs` cubre vivo + copia y el rechazo de un sufijo con separadores. Bundle `index-DNWC9fKU.js`. La ventana no se ha pulsado.
- [x] En rehacer, tramo y pistas, el nombre se escribe al lado de REMIX y viaja en `output_name`. Vacío sigue usando el nombre del original con `-remix`. La vista del nombre pedido, OK.

## [R16] Lo que sobra continúa la base y el recorte entra una vez — contrato histórico 2026-10-16, sustituido en Por pistas por R19

**Vigencia:** la decisión R19 del 24/10 sustituye la ampliación de Por pistas por `repeat_crossfade` y repite el recorte marcado; ya no exige continuación generativa ni entrada única del recorte en esa ruta. El mecanismo `continue_bed` y sus pruebas históricas se conservan para compatibilidad; no deben reactivarse para satisfacer las casillas antiguas siguientes. Ver R19 y evidencia del 26/10.

**Como** usuario, **quiero** que una duración mayor que la canción continúe el final de la base que el remix ya creó, y que el recorte marcado entre una vez al empezar esa parte, **para** no rellenar el tiempo sobrante con un bucle de ese trozo.

**Decisión**: el motor instalado es SFT. La continuación es repaint del final, en trozos de `continuation_min_seconds` a `continuation_max_seconds` (3–90 s). El lote de cada trozo es `continuation_batch_size` 1. El lote 2, los 50 pasos, guidance 9, thinking, use_cot y use_format siguen como están. No se activan complete, lego ni extract, y no se descarga el modelo base. El recorte, si se marca, se toma de la base ya creada y se superpone una vez donde empieza lo que sobra, sin estirarlo y sin repetirlo. Sin recorte, solo continúa la base. El corte de 2 BPM se mide en el audio final. Un BPM fuera de tolerancia detiene el trabajo. Esto no cierra R9, R10, B6 ni B7. No se genera audio hasta que el usuario pida el remix.

- [ ] Si la duración pedida supera la de la base, el plan es `continue_bed` y los trozos respetan el mínimo y el máximo de la configuración.
- [ ] El payload del trozo es repaint, con el inicio en el final de la base, el final por delante, lote 1, `thinking` y `use_format` apagados, y el mismo BPM y la misma caption.
- [ ] El recorte entra una sola vez al empezar lo que sobra. La base anterior queda igual. No hay una segunda copia.
- [ ] La mesa dice continuación y recorte. Vacío no envía un sample. El fundido de repetición no se envía.
- [ ] El corte de 2 BPM no se baja. No se publica un audio de esta historia en esta entrega.

## [R17] La ampliación continúa la misma música y se entrega — pedido 2026-10-17

**Estado sincronizado 2026-11-11:** el contrato de entrega con medición final incierta tiene PASS limitado con audio real guardado (`logs/review-cont-20261022/r17-real-verdict.json`); no acredita uniformidad musical ni cierra B6/B7/R9/R10. Las casillas de `continue_bed` describen su contrato histórico. R19 cambia la ampliación nueva de Por pistas a repetición y el recorte se repite; las regresiones del 26/10 conservan el comportamiento legado sin reactivar continuación en esa ruta.

**Como** usuario, **quiero** que un remix por pistas con duración mayor siga la misma música y meta el recorte, y que el trabajo lo entregue en vez de morir por una medición final incierta, **para** no perder toda la GPU pagada después de que la base ya se midió y verificó.

**Decisión**: en Por pistas, antes de continuar la base, la mezcla ya exige pulso medible (`require_measured_tempo`, confianza mínima 0,12) y ya cumple el BPM pedido (un solo atempo si estaba fuera de los 2 BPM; `verify_requested_tempo` tras el ajuste). La continuación es repaint de esa misma base, con el mismo estilo y el mismo BPM. Si después de ampliar y exportar la medición del archivo final vuelve a ser incierta (los mismos cortes del detector, sin bajar ningún umbral), el trabajo se entrega con la medida de la base —ya verificada— como tempo acreditado y un aviso honesto de que el pulso de la ampliación no se pudo re-medir. Un BPM final medido y concluyente fuera de tolerancia sigue deteniendo el trabajo; un groove incierto ya no tumba una ampliación cuya base se verificó. Sin PASS/APPROVE esta historia no queda cerrada; esto no cierra B6, B7, R9 ni R10.

- [ ] Si la medición del archivo ampliado (`continue_bed`) es incierta y la mezcla base se verificó antes, el trabajo termina con `succeeded`, el tempo acreditado es el de la base y el aviso dice que el pulso de la ampliación no se pudo re-medir.
- [ ] La ficha conserva la medición de la base con su procedencia y el aviso; no se inventa una medición del archivo final.
- [ ] Si la medición final es concluyente y cumple tolerancia, se publica como hoy. Si es concluyente y no la cumple, el trabajo falla como hoy.
- [ ] El recorte sigue entrando una sola vez. Los cortes del detector (hombro 1,25, confianza 0,12) no se bajan.
- [ ] `repeat_crossfade` y el scope full conservan su comportamiento actual (ensanchamiento y reintentos).
- [ ] Pruebas nuevas de la rama incierta y de la rama concluyente; suite verde.

## Corrección de estabilidad con GPU compartida — autorizada 2026-10-18

El usuario autoriza corregir los tres hallazgos de la revisión actual y optimizar estabilidad, instalar NumPy exclusivamente en `backend/venv` y ejecutar una generación real de Musicia compartiendo la GPU ocupada. No amplía esta entrega a los criterios técnicos anteriores R9/R10/B6/Q2. ComfyUI y sus procesos se preservan. Continúa el perfil SFT/50 pasos/guidance 9/lote 2 y la traducción en CPU.

- [x] El supervisor periódico preserva un motor con proceso presente o puerto abierto aunque `/health` tarde; solo arranca uno ausente. Se mantienen HOLD, exclusión entre supervisores y rearme explícito. Prueba CPU con HTTP retardado y PID propio estable, sin tocar procesos ajenos.
- [x] El arranque usa el modelo SFT y LM configurados desde el principio: no carga Turbo para cambiar después. La política de offload del perfil de 8 GB se configura explícitamente para evitar que el servidor REST mantenga el DiT en GPU por su default; no cambia pasos/guidance/lote.
- [x] NumPy figura en requirements y se importa realmente con el Python de la API. La continuación usa vistas PCM y validación vectorizada para reducir copias y trabajo Python, preservando muestras, canales, duración y rechazo de NaN/Inf. Medición CPU antes/después sobre el mismo audio real.
- [x] R17 conserva continuación y recorte ante pulso final incierto usando únicamente la medición previa verificada con procedencia y aviso; un BPM final concluyente fuera de tolerancia falla. Regresión del flujo completo con recorte menor que la canción.
- [x] Suites backend/frontend, lint/build y reviewer/tester explícitos (PASS CPU 312/0/2, frontend 62/62, build/lint 0). Generación real ejecutada con perfil aprobado: PID 17108 estable ante 3 sondeos de ensure_local; la difusión completó los 50 pasos a las 11:47:11 (402,4 s), pero el trabajo falló por timeout a las 12:05:18 (1800 s) durante la decodificación VAE (tiled_decode) por contención con ComfyUI (~11 GB RAM/GPU activa). Registrado el fallo real en job-final.json y e2e.log sin cerrar aplicaciones ajenas. Procesos del motor propio terminados y VRAM liberada a las 12:07:41.

## [R18] Musicia libera su GPU al acabar — implementada, cierre integral pendiente

**Petición y aprobación**: al terminar su trabajo, Musicia debe liberar la GPU; el usuario aprueba «Sí, liberar por completo al terminar». **Plan autorizado**: detener exclusivamente el proceso del motor propio cuando terminen todas las operaciones de Musicia que lo necesitan (éxito, fallo o cancelación); mantener API y ventana disponibles. La siguiente petición arranca el motor bajo exclusión y espera su disponibilidad real. El supervisor respeta la pausa de reposo y no lo relanza periódicamente. Separación termina su proceso propio como hasta ahora; otros programas GPU se preservan.

**Implementación existente**: coordinación del ciclo del motor en `backend/engine_lifecycle.py` y `backend/main.py`, señal de reposo y PID propio en scripts de arranque/supervisión, estado de reposo visible y envío permitido desde frontend. Configuración central para política/tiempos; sin endpoints ficticios de descarga ni cambios al perfil SFT. La pausa de reposo no sustituye a SALIR ni borra su marca. Se comprueban operaciones solapadas y carreras inicio/fin antes de parar un motor.

**Incidencia reproducida el 2026-10-21 durante la A/B**: la parada esperaba solo al launcher del venv y comprobaba el puerto una vez. Se corrigieron la identificación y espera de la pareja launcher/intérprete, el reconocimiento del host de consola de Windows sin señalarlo y los metadatos CIM incompletos durante la salida. La primera comprobación falló pese a liberar 4644 MiB preservando ComfyUI; no se presenta ese intento como PASS.

**Evidencia posterior:** el 20/10 se demostró generación → reposo → nueva generación (`logs/e2e-result.json`, `logs/e2e-r18-phase23.json`, tester PASS y reviewer APPROVE registrados en memory). La corrección de identidad/parada del 21/10 tiene APPROVE del reviewer, 26 regresiones OK y ciclo real lazy con PASS independiente (`logs/listening-ab-20261021/r18-fix/tester-cycle-audit.json`, `cycle-real-v4-result.json`). El ciclo lazy no inicializó el modelo. R18 está implementada, pero su cierre integral sigue abierto: no se acreditan todas las rutas GPU con error/cancelación y sus invariantes por esos resultados. Las casillas siguientes requieren consolidar su evidencia completa, no repetir decisiones de implementación.

- [ ] El último trabajo que usó el motor deja su proceso detenido y su VRAM liberada, incluida terminación con error/cancelación; no interrumpe otra operación ni confunde una separación con una generación.
- [ ] El watchdog respeta reposo. Nueva petición vuelve a arrancar exactamente un motor; UI distingue reposo de error y conserva uso normal. API y biblioteca siguen disponibles.
- [ ] Solo se actúa sobre PID identificado como motor de este proyecto; ComfyUI permanece vivo. Medir VRAM/procesos antes, durante y después, sin atribuir a Musicia memoria de otros procesos.
- [ ] Regresiones de concurrencia y reposo, lint/build, tester PASS/reviewer APPROVE y recorrido real de generación → liberación → nueva disponibilidad. La recarga del modelo añade latencia al siguiente trabajo y debe declararse.


## [B7-DIAG] Remix: diagnóstico por escucha de estilo/obediencia y mezcla/voces - propuesto 2026-10-20

**Estado**: APROBADO por el usuario el 2026-10-20 (orquestador supremo, "Aprobado, lanza Fase 0"). Fase 0 ejecutada y escuchada ese día: C (voz original + base nueva) «MUY BIEN»; A/B por pistas «PEORES», «CORTAPEGAS» y «NO HAY BOMBOS» (memory 2026-10-20 (5)). Las mejoras posteriores se registran en B8/B8b/B9b/R19; B7 permanece abierta, sin aprobación musical general.

**Contexto**: veredicto de oído del usuario (2026-10-20, memory 2026-10-20 (3)) sobre REMIX: "no es malo, pero no bueno", con los ejes **estilo/obediencia al prompt** y **mezcla/voces**. El usuario escuchó las opciones **Por pistas** y **Dejar la voz y crear base**. Decisión del coordinador: diagnosticar antes de tocar código, generando las pruebas el agente (fase 0). **Petición explícita y general del usuario**: cuando se mejoren estas cosas, **revisar también las demás opciones** (resto de rutas de remix y de CREAR) - no mejorar en aislamiento.

**Cumplimiento de reglas (AGENTS.md)**:
- NO HARDCODE: cualquier umbral nuevo (ganancias, fuerzas, tolerancias) nace en `config.py`/configuración, no en código.
- NO STUB / NO FAKE: la fase 0 genera audio real, verifica archivo (existe, duración > 0, exit 0) y mide; nada de éxitos simulados.
- LOCAL-FIRST: todo el diagnóstico y las mejoras corren en la máquina del usuario; sin servicios en la nube.
- BITÁCORA: cada paso, prueba y veredicto se anota en `memory.md` con fecha.
- Fidelidad del prompt (contrato cerrado 2026-10-12): el texto literal del cuadro no se reescribe; cualquier ayuda para pasar de etiqueta a frase es **optativa y visible**.
- TESTER PASS + REVIEWER APPROVE explícitos antes de declarar nada HECHO; el cierre de **B7/R9 exige el veredicto de oído del usuario**, no el técnico.
- GPU de 8 GB compartida con ComfyUI (W5): medir con `nvidia-smi` antes; no tocar procesos ajenos.

**Pasos de implementación**:

*Fase 0 - diagnóstico por escucha (sin tocar código de producto)*
1. Elegir fuente: por defecto `Arroja la bomba` (ya tiene diagnóstico CXL con WAVs y trabajo conocidos); si el usuario indica otra canción, se usa la suya.
2. Generar 3 variantes reales con el perfil SFT vigente (50 pasos, guidance 9, semillas fijadas y registradas): **(A)** Por pistas, batería en transformar, etiqueta corta `gabber, hardcore` (control = lo ya oído); **(B)** Por pistas, batería en transformar, frase descriptiva que nombra los sonidos (solo vocabulario del modelo, sin inventar); **(C)** Dejar la voz y crear base, con la frase descriptiva. Archivos a tocar: ninguno de producto; evidencia en `logs/`.
3. Verificación E2E de cada variante: fichero existe, duración > 0, ffprobe/pydub OK, ficha con prompt/semilla, jobs reales.
4. Medición objetiva (además del oído): nivel de la voz frente a la pista/base transformada en dB, correlación de la pista nueva con la generación (método ya usado en CXL), y si el estilo cayó en el stem correcto.
5. El usuario oye las tres y sentencia por eje (estilo, mezcla). Veredicto en `memory.md`.

*Fase 1 - decisiones de mejora (cada una se especifica y aprueba por separado)*
6. Candidatos según la escucha (NO pre-aprobados): fuerza de cover en Por pistas (hoy 0,2 por defecto), ayuda optativa para convertir etiqueta en frase descriptiva, balance de mezcla voz/base (hoy la voz original manda y el acompañamiento original puede estar casi en silencio), y que con varias pistas en transformar el estilo caiga en el stem correcto (hoy solo está resuelto el caso de una pista). Cada candidato aprobado se redacta como requisito propio con sus criterios.

*Revisión general de las demás opciones (obligatoria, petición del usuario)*
7. Tras CADA mejora de la fase 1, auditar el resto de rutas de remix (**Rehacer, Cambiar un trozo, Conservar/Quitar, Ajustar**) y las rutas de **CREAR** (Música, Canción con voz, Acompañamiento nuevo, Otra versión): mismo contrato de envío al motor (payload idéntico al preview), tests de payload/fidelidad en verde para cada una, y comprobación de que ninguna se rompe ni diverge. Resultado de esa revisión, opción por opción, en la bitácora. Si una opción queda afectada, se redacta su criterio antes de dar la mejora por buena.

*Fase 2 - verificación y cierre*
8. E2E real de las rutas tocadas + suites backend y frontend + lint/build + TESTER PASS + REVIEWER APPROVE.
9. Segunda escucha del usuario sobre las mejoras; solo su sentencia puede cerrar B7 en lo que afecte a este alcance. Actualizar `spec/03-PENDIENTES.md`.

**Riesgos y límites**:
- No se cierra B7, R9 ni F3 sin el veredicto de oído posterior; el PASS técnico no sustituye la escucha.
- No se inventa texto (frases salen del vocabulario/captions del modelo: `genres_vocab.txt`, `style_catalog.json`).
- No se activan complete/lego/extract ni se cambia el perfil SFT (50 pasos, guidance 9) sin aprobación nueva.
- No se tocan ni se cierran procesos ajenos (ComfyUI); se mide VRAM antes/durante/después.
- Fase 1 solo aborda lo que la escucha de la fase 0 acuse; el resto queda abierto (candidatos no aprobados = no se tocan).

**Impacto**: la fase 0 no modifica código de producto (solo genera, mide y archiva); la fase 1 son cambios tácticos con spec propia y su revisión de las demás opciones, que reduce el riesgo de regresión silenciosa en rutas no tocadas. No entorpece el roadmap (B6, R18-cierre, R9/R10/Q2 siguen con su propio carril) y añade evidencia donde hoy solo hay sentencia de oído.

**Verificación**: fase 0 = E2E real (exit 0, archivos con duración > 0) + mediciones + sentencia del usuario; fase 2 = suites completas + lint/build + PASS + APPROVE + escucha final.

## [B8] Por pistas suena a corta-y-pega: huecos y saltos de bombo en la ampliacion - propuesto 2026-10-20

**Estado**: APROBADO por el usuario el 2026-10-20 ("Aprobado, empieza") e implementado. B8+B8b produjeron dos MP3 de 240 s con mediciones reales de uniones/pulso (memory 2026-10-20 (12), `logs/b8-verif-20261020/medicion-comparativa.json`); escucha de cierre pendiente. Desde R19, Por pistas amplía repitiendo material real: el contrato generativo descrito abajo es histórico y su maquinaria queda conservada sin activarse en esa ruta.

**Contexto**: veredicto de oido del usuario en la Fase 0 de [B7-DIAG] (memory 2026-10-20 (5)): las variantes por pistas (A etiqueta, B frase descriptiva) suenan "cortapegas" y "no hay bombos"; la variante C (dejar la voz + base nueva) suena "muy bien"; A y B son "peores que C, mejorables". La medicion temporal del bombo (banda 40-120 Hz, ventanas de 4 s, `logs/b7-diag-20261020/medicion-bombo-tiempo.json`) localiza el problema en las 240 s: (1) **salto de nivel en t~52 s** - el tramo original/transformado va a 46-74 dB y la ampliacion por repaint salta a 84-86 dB de golpe; (2) **huecos de bombo** de 4-8 s en t~132-140 s (ventanas a 9-16 dB frente a una mediana ~80); (3) **cierre sin bombo** en los ultimos 12-16 s (16-23 dB); (4) en A, el tramo original transformado queda ~9 dB por debajo del bombo del original (la etiqueta corta genera kit sin bombo; la frase descriptiva lo recupera, medido en `medicion-bombo.json`).

**Cumplimiento de reglas (AGENTS.md)**: NO HARDCODE (cualquier umbral nuevo - tolerancia de discontinuidad, nivel objetivo de la ampliacion - nace en config); NO STUB/NO FAKE (verificacion con audio medido y oido real, no simulado); LOCAL-FIRST; BITACORA; tester PASS + reviewer APPROVE; el cierre lo da el oido del usuario; revision obligatoria de las demas opciones tras el cambio (paso 7 del plan [B7-DIAG], peticion del usuario). Se conserva el perfil SFT (50 pasos, guidance 9) y los contratos de fidelidad del prompt.

**Pasos de implementacion**:
1. Diagnostico de codigo (sin cambios): leer el flujo de ampliacion de `remix_project.py`/continuacion (trozos de repaint `continuacion-N-M.wav`, `transition_seconds`, crossfades, beat_clock) y explicar mecanicamente los tres fenomenos medidos (salto t~52, huecos t~132, cierre). Informe en bitacora antes de tocar nada.
2. Correccion tecnica de la ampliacion, por el mecanismo que el paso 1 demuestre responsable: transiciones alineadas al compas y/o crossfade continuo entre trozos; sin huecos de silencio entre trozos; igualdad de nivel entre el tramo original y la ampliacion (dentro de tolerancia de config); el cierre no pierde el bombo. Los valores van a config, no al codigo.
3. Verificacion medible (mismo metodo de la Fase 0): nueva corrida por pistas sobre `f6fc62fe-Arroja la bomba.mp3` (semilla fijada) y medicion temporal del bombo - sin saltos de discontinuidad por encima de la tolerancia, sin ventanas hueco, cierre con bombo. Comparativa antes/despues en `logs/`.
4. Escucha del usuario: sentencia "sin cortapegas" o no. Sin su oido, no hay cierre.
5. Revision de las demas opciones (obligatoria): tras el cambio, auditar Rehacer, Cambiar un trozo, Conservar/Quitar, Ajustar y las rutas de CREAR (envio = preview, suites, payload), porque la ampliacion/continuacion es compartida por varios flujos. Resultado opcion por opcion en bitacora; si algo queda afectado, spec antes de darlo por bueno.
6. Suites backend/frontend + lint/build + TESTER PASS + REVIEWER APPROVE. Actualizar `spec/03-PENDIENTES.md`.

**Fuera de alcance de B8 (se dejan anotados)**: la ayuda optativa etiqueta -> frase descriptiva (medida como beneficiosa en Fase 0, requisito propio aparte); el nivel de la pista transformada respecto a la voz; mejoras de C (funciona bien); cambios de perfil SFT/guidance.

**Riesgos y limites**: la ampliacion es repaint del motor (tarda y cuesta GPU); se mide VRAM antes (GPU compartida con ComfyUI, no se tocan procesos ajenos); si el hueco viene de la cola/descarga del motor (R17/Q2), el arreglo puede tocar la recuperacion de trabajos - se verificara con la regresion existente; sin promesas de cierre hasta el oido del usuario.

**Impacto**: arregla la ruta de remix que el usuario usa (Por pistas) en el punto que su oido acuso; no entorpece B6, R9, R10, Q2 ni el cierre de R18; reduce la dependencia de que el usuario "adopte" la frase perfecta. Si la ampliacion compartida cambia, la revision del paso 5 protege al resto.

**Verificacion**: E2E real (job exitoso, MP3 240 s), medicion temporal de bombo antes/despues con el metodo de Fase 0, escucha del usuario, suites completas + lint/build, PASS + APPROVE.


## [B8b] Reintentos de trozo sin pulso en la continuacion - aprobado 2026-10-20

**Estado**: APROBADO por el usuario el 2026-10-20 ("no se...atacale") e IMPLEMENTADO.

**Contexto**: B8 corrigio las uniones (medido: salto max 4,9 dB, 0 huecos, cierre con bombo), pero la regeneracion `d4fb37a5` fallo porque un sorteo del motor genero contenido sin bombo ni compas en dos trozos (variante 2) y R11 rechazo el lote. La investigacion del dia (memory 2026-10-20 (9)) confirmo que el fabricante resuelve estos sorteos con mas muestras y tamizado, y que la semilla no controla el muestreo del LM. Los trozos de continuacion nunca tuvieron reintentos: debilidad preexistente, no regresion de B8.

**Implementado**: `screen_continuation_chunk` (remix_project.py) criba cada trozo recien repintado con el detector del proyecto (`detect_groove`) sobre la region repintada; confianza minima = `timeline_min_groove_confidence` (config existente). Sin pulso medible => otra muestra con semilla nueva (`replacement_request_seed`) hasta `full_groove_retries` (config existente, 2). Cero umbrales nuevos en codigo. Agotados los reintentos se conserva el ultimo sorteo y R11 sigue decidiendo al final: sin exitos falsos. Trazabilidad: cada sorteo se conserva (`continuacion-i-n-k.wav`) y cada trozo guarda `attempts` y `groove_notice`. Un BPM medido conclusive fuera de tolerancia NO se reintenta aqui: eso es R11.

**Verificacion**: focal remix 115 OK (test de cribado nuevo + test de reintento con arnés de motor que devuelve trozo mudo la primera vez); suite completa backend 374 OK (2 omitidos). Regeneración real posterior ejecutada el 20/10: job `6b2aae2c73854652959d33c868257b96`, dos MP3 de 240 s, reintento real `attempts=3` y tempo medido 160,0/160,32 (memory 2026-10-20 (12)). Pendiente oído del usuario. R19 sustituye el uso de continuación en ampliaciones nuevas de Por pistas; B8b se conserva como contrato legado, sin reactivarlo.

## [B9] Ayuda etiqueta->frase, ceñida a los estilos que dice el modelo - aprobado 2026-10-20

**Vigencia:** la implementación y verificación inicial siguientes son históricas. La auditoría del 21/10 encontró defectos reales; B9b sustituyó esa selección automática por principal/matices explícitos y conserva detalles propios y QUITAR. El contrato vigente está en B9b, verificado técnicamente y sin aprobación artística global. No reintroducir `auto_prompt.js` ni la expansión antigua para satisfacer este bloque histórico.

**Estado**: APROBADO por el usuario el 2026-10-20 («es bastante util poder hacer lo que pida»; UX elegida «Automatico + editable»; orden «B9 y luego B8c»). Condicion explicita del usuario: **CEÑIRSE A LOS ESTILOS QUE DICE EL MODELO**.

**Contexto medido**: en Fase 0 la etiqueta «gabber, hardcore» sola dio bombo a 59 dB y la frase descriptiva 71 dB. La documentacion oficial revisada el mismo dia (memory (11)) establece: el campo genres del motor es una whitelist de `genres_vocab.txt` (178.572 lineas literales; lo que no es linea, el modelo no puede emitirlo) y en remix/copy/repaint el LM se omite, así que nadie reescribe los captions por dentro. La app ya sirve ese vocabulario (`genre_glossary.py`, LOCAL-FIRST) y las clausulas del catalogo se validan contra los 400 captions locales del fabricante.

**Regla innegobiable (palabra del usuario)**: todo lo que la ayuda annada al prompt tiene que ser lo que el modelo declara:
- Genero = linea literal de `genres_vocab.txt`. Si un estilo reconocido no tiene esa linea, NO se annade nada de el y se avisa (NO FAKE).
- Descripcion = solo clausulas del `style_catalog.json` ya validadas contra los captions del fabricante. Sin texto inventado, sin nombres nuevos, sin frases caseras.
- El texto del usuario nunca se reescribe: solo se annade, declarado en `additions`/`genres`, y la UI ofrece QUITAR.

**Implementado**:
- `prompt_enhancer.enhance_prompt` usa `find_styles` (plural) y annade por cada estilo reconocido y confirmado en el vocabulario su clausula validada (no duplicada si ya esta escrita; respeta negaciones via find_styles). Varios estilos en un texto => aviso (documentacion oficial: refuerzo por repeticion o evolucion temporal, no combinar opuestos a ciegas). El BPM explicito sigue la logica de R10 y se propone detras de las clausulas.
- UI `PromptTools`: el borrador se arma automaticamente (debounce) y se aplica SOLO cuando la persona no lo ha modificado tras la ultima aplicacion (regla pura en `frontend/src/auto_prompt.js`): borrar el annadido no vuelve a pelear; «QUITAR» revierte al texto propio. Se conservan glosario, chips y variantes.

**Verificacion**: contratos B9 en `test_prompt_style.py` (etiqueta->clausula, no duplicar, negaciones, varios estilos con aviso, estilo sin linea del modelo no se annade, limite de caracteres) + test node `auto_prompt.test.js` + build frontend.

### B9 — diagnóstico de fidelidad del 2026-10-21

La revisión actual devuelve **CHANGES_REQUESTED (sd-reviewer) + FAIL (sd-tester)**: expansión contradictoria, detección de estilos sobre texto añadido por la propia app, pérdida de texto libre al seleccionar y ayuda automática ausente en Crear/campos de pista. Las suites focales y lint/build verdes no cubren esos fallos. Evidencia y plan: `logs/prompt-audit-20261021/diagnostico-y-plan.md`, `tester-counterexamples.json` y `tester-verdict.json`. No se acredita el cierre B9/R10 con esas pruebas.

### [B9b] Principal y matices — cierre técnico y UI por grupos verificados; escucha y fidelidad musical pendientes

El usuario ha elegido explícitamente **un estilo principal y los demás como matices** el 2026-10-21. **Plan aprobado con «SI»; implementación realizada y verificada.** Selecciones, detalles propios y resultado derivado se conservan por separado; se traducen los detalles antes de componer el caption inglés.

**Estado: cerrada a nivel técnico** (criterios 1–4, 6 y la parte textual del 5). Evidencia: PASS explícito del sd-tester en `logs/prompt-audit-20261021/tester-b9b-final.json` (backend `Ran 410 tests ... OK (skipped=2)`; frontend 73/73, lint y build verdes; UI real por Electron con DOM y HTTP reales) y APPROVE explícito del sd-reviewer tras relectura de archivos completos. Re-verificación de continuación el 2026-10-21: suite completa exit 0 (`Ran 410 tests in 260.932s; OK (skipped=2)`) y focal exit 0 (`Ran 88 tests; OK`). Detalle en `memory.md`.

**Estado de pendientes sincronizado 2026-11-11:** `b9b_integral_status = PENDING_E2E` describe la primera pasada del 21/10, cuando no se ejecutó la UI por grupos para preservar ComfyUI. Ese hueco de interfaz fue cubierto por los recorridos reales del 22/10 citados abajo y por `logs/fix-review-20261026/ui-run-02/result.json`. La generación A/B local tiene archivos verificados; siguen pendientes la comparación/escucha del usuario y la fidelidad musical general, incluida la negación audible en el caso real por pistas. El intento previo sin MP3 por `ConnectionRefusedError` no acredita caída de la API: la revisión posterior documenta contención de VRAM (de 6 s/it a 99 s/it) y API sin reinicio.

**Audio real A/B (ejecutado y verificado el 2026-10-21, `logs/prompt-audit-20261021/audio-run-02` y `audio-run-03`):** generación local con el perfil SFT vigente sin cambiarlo (50 pasos, guidance 9.0, lote 2, LM 0.6B, sin thinking/COT) y con el motor real. Caso control `techno, trance. sin voz` (job `aaf8abe1…`): **succeeded**, difusión 50/50 en 14 s a 6,08 it/s, 2 MP3 con ffprobe exit 0 y 20,000000 s. Caso estructurado principal techno + matiz trance (job `d51c2e38…`): **succeeded**, difusión 50/50 en 14 s a 6,09 it/s, 2 MP3 con ffprobe exit 0 y 20,000000 s. Los cuatro MP3 tienen hashes SHA-256 distintos. El prompt realmente enviado al motor en el caso estructurado fue `Predominantly techno, with subtle influences of trance. without a voice, …`; el control conserva su prompt literal. La VRAM de ComfyUI se liberó con su propio `POST /free` (HTTP 200), **sin detener el proceso ajeno**. Ver detalle en `memory.md`.

**Límite de cierre:** la validez técnica del audio está acreditada (archivo existe, no vacío, decodificable, duración > 0, `effective_parameters` de preview = ejecución), al igual que los recorridos UI por grupos citados. **No se acredita fidelidad musical ni cierre integral B9/R10**: la comparación y la escucha A/B quedan `PENDING_USER`; las pruebas de caption no demuestran por sí solas el cumplimiento audible de «sin bombo».

**Nueva pareja de escucha, 2026-10-21**: `logs/listening-ab-20261021/tester-ab-final.json` acredita **PASS técnico independiente** de principal techno frente a principal techno + matiz trance, ambos con preparación estructurada, descripciones, 20 s y mismo perfil. Cuatro MP3 válidos, decodificados y descargados por HTTP con bytes idénticos al disco. Las primeras variantes comparten semilla 424242; las segundas tienen semillas distintas y no forman pareja equivalente. La comparación no acredita determinismo completo ni fidelidad artística; escucha `PENDING_USER`. UI por grupos aún pendiente en aquella pasada; estado superado por los recorridos del 22/10 y 26/10 citados a continuación.
**Por pistas, la pista hereda el estilo del general (decisión del usuario, 2026-10-22)**: en «Cambiar por pistas», cada pista transformada usa el estilo del prompt general (principal y matices) mientras no se elija otro en el glosario de esa pista; si se elige, ese manda para esa pista. Con ello el texto de la pista se compone con su papel y su ficha, en su propia línea, y deja de quedar pegado al final de la descripción global (que el motor leía como una sola frase). Heredado el estilo, la traducción del texto de la pista usa la vía fiable de exclusiones y deja de producir inglés roto. **La herencia es por papel (copia al escribir), fijada el 2026-10-22 tras revisión con defectos reales: la pista hereda papel por papel lo que el usuario no toca (principal, matices, ficha) y manda en ese papel lo que sí toca; por tanto un matiz elegido en la pista no se pierde por tener principal heredado, y un papel tocado deja de heredarse y no se reinserta.** Exclusión por pista: una exclusión declarada en cualquier pista veta en todo el conjunto la descripción que la contradiga. Evidencia real con GPU: `logs/listening-ab-20261021/ui-groups-inherit-01` (PASS), `ui-groups-nodesc-02` (PASS, caption solo con el papel y el texto de la pista) y `ui-groups-run-06` (PASS, regresión del caso «sin bombo»). Pruebas: `frontend/src/style_prompt.test.js` y `backend/test_prompt_style.py`.

**Exclusiones instrumentales: catálogo ampliado y traducción al inglés (2026-10-22)**: una exclusión que el catálogo no reconoce no puede contrastarse y antes se comía la ficha entera del estilo (con lo que se perdían los instrumentos que esa ficha sí describía). `style_catalog.json` declara 26 familias de exclusión con su palabra en español y su `caption_key` en inglés; cada `caption_key` debe encontrar algo en los 400 captions del fabricante (test en `test_realism.py`). Con eso, «sin caja» ya no se come la ficha: solo omite la descripción que la contradice. Además, la exclusión viaja al motor **en inglés**: las negaciones en español que el catálogo reconoce se traducen con el NLLB local, tramo a tramo, dejando el resto del texto intacto («gabber sin bombo» → «gabber without kick»); si el objeto es una palabra que el modelo ya usa («no drums»), el texto no se toca. Medido: «gabber sin caja y sin bajo» → «gabber without drums and without bass». Límite declarado: una petición positiva escrita a mano en la ruta literal («gabber con bateria») puede seguir sin traducirse si el detector se abstiene; en «Por pistas» no aplica.




**Estado de la verificación tras los cambios del 2026-10-22:** suite backend completa **432 tests, 0 FAIL, 0 ERR** y suite frontend **74/74** con ESLint limpio; los cuatro recorridos reales de UI por pistas (`ui-groups-inherit-01`, `ui-groups-nodesc-02`, `ui-groups-run-06`, `ui-groups-run-07`) pasan. **Re-verificación de continuación el 2026-10-22** (tras los arreglos de la herencia por papel descritos arriba): suite backend completa **435 tests OK (skipped=2)** en 305,6 s (`logs/review-cont-20261022/backend-suite.err`); R17 **PASS** en 62,65 s con audio real ya guardado (`logs/review-cont-20261022/r17-real-verdict.json`); suite frontend **77/77** (`frontend-final.log`), ESLint exit 0 (`lint-final.log`) y build exit 0 (`build-final.log`); los tres logs son posteriores a la última edición de código (13:17:58); script ejecutable de la herencia con los cuatro casos A/B/B2/C/D en OK (`logs/review-cont-20261022/prueba_herencia.log`). **La A/B de audio del caso de la batería NO está hecha**: el intento real por pistas (caso A, trabajo `8e57f079…`) no dejó ningún MP3 verificado de esa pareja ni veredicto de audio. La atribución inicial a pérdida del listener por `WinError 64` fue descartada como falso positivo en la revisión posterior del 22/10 (memory, rectificación T8): el listener siguió sirviendo peticiones. No se presenta aquella hipótesis como causa acreditada de la prueba incompleta. Queda declarado `PENDING`: **no se afirma que el bombo suene distinto**, solo que el caption ya no se contradice a sí mismo. Vías de reenganche, a elegir por el usuario: (a) A/B directo de caption con `POST /music/generate` y la misma semilla, sin el pipeline de pistas; (b) repetir el pipeline por pistas con la máquina sin procesos ajenos compitiendo por CPU/VRAM; (c) llamada literal con estilo seleccionado para no depender de la herencia. T8 consta en `spec/03-PENDIENTES.md` como falso positivo cerrado, no como deuda vigente. La ausencia de esa A/B musical sigue abierta por su propio criterio.

**Criterios de aceptación B9b aprobados:**

1. Principal y matices son elecciones explícitas con procedencia separada del texto propio. Añadir, cambiar y quitar estilos no borra detalles ni exclusiones. No se elige principal silenciosamente ni se inventan porcentajes de mezcla.
2. La preparación compartida conserva nombres literales seleccionados y expresa principal e influencias en inglés. Solo añade descripciones existentes compatibles con lo escrito; no asigna instrumentos a los matices. Una etiqueta sin descripción se conserva sin fingir una definición oficial.
3. La prosa derivada no se reanaliza como selección nueva. Dos preparaciones de las mismas elecciones/detalles producen el mismo resultado. La edición y QUITAR conservan el texto propio y no provocan reinserciones automáticas.
4. Crear, Remix, acompañamiento y campos por pista usan el mismo preparador. La vista y la petición de generación usan el mismo texto efectivo; ninguna carrera de debounce permite enviar un resultado anterior. BPM, tono y compás permanecen en sus controles.
5. Regresiones de los contraejemplos del diagnóstico, contratos preview/envío, suites relevantes, lint y build verdes. Prueba real de UI/API y generación local con evidencia de archivo, duración y parámetros; fidelidad artística pendiente de escucha del usuario. PASS independiente del tester y APPROVE del reviewer necesarios para cierre técnico.
6. Sin instalaciones, nube ni cambios al perfil SFT, separación, criba de bombo o continuación B8/B8b. Compatibilidad de peticiones sin selección estructurada preservada.

## [B9c] Fichas documentadas del glosario — aprobado 2026-11-12, en implementación

**Sustitución (2026-12-10, 1.3.97):** la decisión posterior del usuario («no pueden haber dos vocabularios… solo debe haber el del modelo») retira las descripciones editoriales del prompt y de la UI y deja el GLOSARIO como líneas literales de `genres_vocab.txt`. Los criterios 2 y 3 de esta historia quedan **históricos**: ya no se aplica ni se muestra una ficha de Musicia. Se conserva la historia y su evidencia; no reintroducir descripciones sin una nueva decisión.

**Petición:** al elegir `techno hard house`, el motor recibe solo `Predominantly techno hard house.` y no su descripción. Diagnóstico reproducido por funciones y cuatro POST reales, sin confundir etiqueta válida con ficha descriptiva. Usuario elige «Descripciones documentadas» y aprueba explícitamente el plan y la primera ficha: «Aprobar el plan y la ficha (recomendado)».

**Alcance aprobado:** fichas exactas de Musicia basadas en fuentes, diferenciadas de definiciones oficiales del fabricante. Primera ampliación: `techno hard house` con caption `A high-energy electronic track with a steady four-on-the-floor rhythm, hard kicks, driving basslines and hypnotic synth patterns.`. Es una síntesis editorial aceptada por el usuario de ejemplos documentados de sus componentes, no una definición publicada del híbrido. Fuentes: ejemplo local ACE-Step `examples/text2music/example_179.json`, revisión `ca1e85fe9430179831e6bc6be790c332190a3866`, y SHARP/Function Loops `https://www.functionloops.com/hard-house.html` (leída 2026-11-12). Informe/plan/evidencia en `logs/glossary-20261112/`.

**Criterios de aceptación:**

1. Fichas ampliables como datos, con etiqueta exacta, caption, procedencia, referencias y fecha. Conservar los 29 estilos existentes y sus selectores; no ampliar silenciosamente la detección automática de texto libre ni heredar fichas por subfrases. `acid jazz` sigue sin ficha mientras no exista una ficha propia aprobada.
2. Seleccionar `techno hard house` como principal conserva literalmente su nombre y añade el caption aprobado cuando las descripciones están activas y no hay exclusiones incompatibles. QUITAR conserva roles/detalles; matices no añaden sus propias recetas instrumentales. Sin acceso web/LM en tiempo de selección.
3. GLOSARIO muestra disponibilidad de descripción antes de elegir y permite leer ficha/procedencia. Tras seleccionar, las herramientas de prompt muestran la descripción realmente aplicada y su procedencia. Sin ficha, se mantiene la etiqueta y un aviso claro; no se declara cobertura completa del vocabulario.
4. Crear, Remix, Voz + base y Por pistas siguen usando el preparador común, conservan detalles/exclusiones y envían el mismo caption efectivo que el mostrado. No se envían respuestas de una selección anterior ni se pega la prosa derivada al texto editable.
5. Regresiones pertinentes, lint/build, API/UI reales y generación local con archivo/duración/parámetros verificables; fidelidad artística pendiente del oído del usuario. PASS del tester y APPROVE del reviewer independientes, archivos completos y bitácora antes de cierre.
6. Sin instalaciones, cambio de perfil SFT, separación/BPM/mezcla/continuación ni alteración del alcance T9–T12. Cobertura del resto de etiquetas sin ficha declarada en spec/03, sin promesa de 178.572 definiciones.
7. **Ajuste del 2026-11-16 (petición del usuario, reproducido con audio real):** sin un principal elegido explícitamente no se añade ninguna ficha. El texto propio es la descripción; antes se añadían las fichas de todos los estilos detectados en la prosa y se contradecían entre sí («guitarras suaves y batería acústica» → «electric guitars» + «nylon-string guitars»). Con principal elegido el comportamiento no cambia. Regresiones en `test_prompt_style.test_prosa_propia_no_recibe_fichas_de_estilos_detectados` y `test_etiqueta_escrita_sin_principal_se_queda_sin_ficha`.
8. **Ajuste del 2026-11-17 (puntuación al unir, caso real «gabber.,»):** cuando el texto ya cierra frase, la descripción del estilo y el BPM se añaden con el separador de frase declarado en `style_catalog.json` (`sentence_separator`, un espacio), nunca con «, »: `Predominantly gabber. A track…`, no `Predominantly gabber., A track…`. Si el texto no cierra frase se conserva la coma. Regresión en `test_prompt_style.JoinedPromptPunctuationTest`.

## [R20] Secuencia visual de pasos, stems propios y origen del material declarado — alcance aprobado; implementación parcial

**Petición del usuario (2026-11-12):** «quiero que la secuencia sea visual, como con botones, y lo de remix ¿se ajusta a la definición?», con la definición industrial de remix (stems independientes, reestructurar, añadir ritmos, cambiar género, colaboraciones) y la de bootleg (grabación o remix sin autorización del artista o su editorial). Pregunta además por el encaje del bootleg en el producto.

**Diagnóstico verificado en el código (2026-11-12), no solo en documentación:**

- Los 4 grupos (`vocals`, `drums`, `bass`, `other`) salen de **separar la mezcla terminada** con Demucs (`source_understanding.py`, `separator_service.py`): no hay stems oficiales ni stem de melodía. El flujo actual es técnicamente un **bootleg**, no un remix con stems.
- `scope=groups` con acción `transform` (`remix_project.py:1477-1602`) mezcla los grupos marcados en un WAV, lo manda al motor como `cover` y **vuelve a separar la generación**: la batería nueva es un trozo de una canción nueva, no un stem generado en contexto.
- El motor **omite el LM en `cover` y `repaint`** y la app manda `use_cot_caption=false`: el caption es el texto escrito, sin planificación ni orden garantizado. **El orden de una secuencia hay que garantizarlo en el tiempo, no en el prompt.**
- Hoy `region_start`/`region_end` admite **una sola región por trabajo**; R19 amplía repitiendo material real, no componiendo secciones.
- No hay colaboraciones: solo «conservar tu voz + base nueva» o voz generada por el mismo motor; `reference` es timbre, no un segundo intérprete.
- `lego`/`extract`/`complete` (las únicas tareas que trabajan a nivel de stem) exigen `acestep-v15-base`, **no instalado** (solo `sft` y `turbo` en `vendor/ACE-Step-1.5/checkpoints/`) y no habilitado por decisión del 2026-10-02.
- Las acciones de bootleg ya existen y están repartidas: `INSTRUMENTAL`, `ACAPELLA`, `LOOP`, `MEDIO/DOBLE TIEMPO`, `FORZAR TEMPO`, `CROSSFADE` y la mezcla de dos temas (`mixer_service.py`, `MixLab.jsx`, `RemixPanel.jsx`, `RemixIAPanel.jsx`). Falta agruparlas y declararlas.

**Definición de producto que se propone (aún sin aprobar):** una app, dos orígenes declarados del material:

- **BOOTLEG**: fuente = una canción terminada → se separa → se remezcla. Es lo que hace hoy Musicia; funciona con material no autorizado, con la limitación del bleeding y la pérdida de la separación.
- **REMIX**: fuente = **stems aportados por el usuario** → se remezcla con material real. Es el flujo de un remix oficial y el techo de calidad sube.

La app no autoriza ni publica nada: la diferencia es de derechos sobre el material y sobre la publicación, no de herramienta.

### [R20.A] Secuencia de pasos visual — rejilla de botones por tramo

**Como** usuario, **quiero** escribir una secuencia de varios tramos con un botón de encendido por tramo, un foco de pista y un texto propio, **para** estructurar un remix por secciones (por ejemplo, 8 pasos donde cambia la batería) sin depender de que el modelo ordene el prompt.

**Criterios de aceptación:**

1. Rejilla de botones: un botón ON/OFF por paso, un selector de foco y un texto de instrucción por paso. Un paso apagado conserva el material original de ese tramo. El selector de foco **solo ofrece los focos que el backend ejecuta**; los pendientes se declaran como tales, nunca como un control que no hace nada.
2. Los tramos se reparten en **compases completos** según el tempo (el medido, o el BPM original revisado a mano). Nunca cortan un golpe por la mitad. **Si no hay un tempo fiable la secuencia se rechaza con un aviso**: no se reparte a ciegas, porque un corte a mitad de golpe destroza el groove.
3. Cada paso activo ejecuta **una llamada real al motor** (`repaint` sobre su intervalo, con el caption de ese paso), aplicada sobre el audio del paso anterior. El progreso se muestra por paso y se puede **parar tras el paso N conservando lo ya generado**; la ficha marca que quedó a medias.
4. El foco por pista (`VOZ`, `BATERÍA`, `BAJO`, `ACOMPAÑAMIENTO`) regenera **solo esa pista de ese tramo**. **Implementado el 2026-11-14** para las cuatro pistas; la ejecución real en GPU y la escucha siguen pendientes ([R20.D]).
5. El texto de cada paso pasa por el mismo preparador común (glosario B9c, exclusiones y matices) y el caption efectivo de cada paso es visible antes de enviar: es **el del servidor**, y solo cuando la respuesta corresponde a las entradas actuales (texto preparado, patrón y estilo común). El preview y el envío mandan el **mismo** texto preparado, así que el caption que se ve es el que viaja al motor; el reparto en compases no depende del texto.
6. La duración final coincide con la del original: la secuencia **conserva la duración** y **no cambia el tempo**. Los campos que no apliquen (`bpm`, `duration_seconds`, `repeat_start/end`, `transition_seconds`, `groups`, `batch_size` distinto de 1) se **rechazan con un error**, no se ignoran en silencio.
7. Coste declarado en la UI: N pasos = N generaciones en GPU (medido: 2 pasos de una canción de 20 s, 72,41 s en total; el primer paso ~52 s y el segundo ~12 s). No se promete resultado rápido.
8. Regresiones backend/frontend, lint/build, API/UI reales y al menos **una** generación real con audio de varios pasos verificable (archivo, duración, ffprobe, parámetros por paso en el recibo). Fidelidad musical y costuras: pendientes de la escucha del usuario. PASS del tester y APPROVE del reviewer sobre los archivos completos.

### [R20.D] Foco por pista en cada paso — las cuatro pistas implementadas 2026-11-14

**Por qué quedó fuera de R20.A:** separar la pista concreta de cada tramo y remezclarla exige una separación por paso (Demucs) además de la llamada al motor: el coste y la calidad de esa separación no están medidos, y ofrecer el selector sin ejecutarlo sería un autoengaño.

**Implementación 2026-11-13 (batería) y 2026-11-14 (resto):** cada paso con foco de pista corta su tramo, separa los cuatro grupos con Demucs, manda el stem de esa pista al motor como cover, separa la generación, monta la pista nueva y recombina el tramo con los otros tres grupos originales; después lo empalma en la timeline con la duración intacta. El umbral de audio restante es **por pista** (`remix.focus_min_remaining_ratio`: voz y acompañamiento 0,25; batería y bajo 0,05) y vive en configuración. Si el separador no aísla la pista nueva, el paso **falla**: no se monta una canción entera como si fuera esa pista. El selector de la UI ofrece las cuatro y `focuses_pending` queda vacío. La vista previa no separa: declara el material como pendiente y avisa de que la separación ocurre al ejecutar.

**Criterios de aceptación:**

1. [x] Cada foco de pista (`vocals`, `drums`, `bass`, `other`) regenera **solo esa pista de ese tramo** (separar ese tramo → motor → remezclar con el resto original conservado).
2. [x] El backend acepta los cinco focos declarados y **rechaza los desconocidos** con un error explícito; cada pista exige su umbral configurado.
3. [x] La UI ofrece las cuatro pistas y no declara ninguna como pendiente.
4. [ ] Verificación: audio real con la pista cambiada y el resto conservado, más la escucha del usuario. **Pendiente:** no se ejecutó una generación GPU con estos focos; las regresiones cubren corte, empalme, duración, montaje y contrato, no la fidelidad musical ni la obediencia del motor con voz.

### [R20.F] Rejilla de patrón por sección (Roland), traducción al modelo y verificación del bombo

**Como** usuario, **quiero** marcar la intención rítmica de la batería en una rejilla opcional de 16 pasos dentro de cada sección de mi secuencia y comprobar después si el modelo respetó lo que marqué. La rejilla se envía como texto; no constituye un condicionamiento temporal que garantice obediencia del motor.

**Por qué**: un secuenciador de patrón y una secuencia de secciones son dos cosas distintas y se complementan. La **sección** expresa lo que debe pasar (intro, subida, drop); el **patrón** expresa los golpes pedidos en cada compás. El modelo recibe esa intención junto con el estilo y puede incumplirla; la medición debe declarar qué ocurrió, sin fabricar aciertos.

**Correcciones autorizadas por el usuario, 2026-11-12:** «arregla lo que debas», secuenciador oculto y opcional, revisión de usabilidad real y bitácora antes de agotar contexto. Se corrigen los hallazgos R1–R9 de `logs/state-review-20261112/reviewer.md` dentro de R20.F, conservando los cambios anteriores. El patrón comienza oculto y desactivado; solo se envía cuando el usuario lo activa. Desactivarlo conserva la edición local para poder recuperarla, pero omite el patrón de la petición. La secuencia de secciones sigue limitada a la acción Secuencia. Cerrar únicamente el editor visual se distingue de desactivar un patrón y su estado activo debe quedar visible.

**Criterios de aceptación:**

1. Cada sección puede llevar un patrón opcional: **16 pasos × 4 instrumentos** (bombo, caja, charles, platillo). En 4/4 son 16 semicorcheas. Los nombres enviados mantienen la identidad de los instrumentos; los registros anteriores de `clap` significan palmas y no se reinterpretan como platillos. La intención se repite en cada compás de la sección; sin patrón no se añade texto rítmico derivado.
2. La app **traduce el patrón a texto en inglés** y lo antepone al caption de esa sección: por ejemplo `Drums: kick on steps 1, 5, 9 and 13; snare on steps 5 and 13.` El texto exacto se ve **antes de enviar**. El patrón **no pasa por el traductor**: conserva la identidad de los instrumentos («hihat» no se convierte en «whistle»). El preview y la ejecución usan el **mismo** constructor de caption: lo que se ve es lo que viaja al motor.
3. El patrón es la fuente de la intención rítmica de la rejilla: se identifica su unidad y repetición y se expresa su prioridad. Se conserva el texto propio; se informa de que instrucciones contradictorias pueden afectar al resultado. No se promete que el modelo obedezca posiciones por recibir prosa. Una rejilla vacía o desactivada no añade instrucciones rítmicas derivadas.
4. Después de generar, se mide el bombo sobre la **salida final** (la que se publica, con `measurement_stage=final_output`; el intermedio de un paso no se presenta como prueba final) y se comprueban todos los compases del tramo, incluido el último incompleto. Cada ataque solo puede satisfacer un objetivo; la tolerancia no permite ventanas ambiguas y el detector admite la resolución de la rejilla. Duración, compás, rejilla y tolerancias proceden de configuración/metadatos. Cada sección muestra los aciertos frente al total de golpes esperados y conserva detalle por compás, errores y golpes extra; si no puede medirse se declara sin éxito falso. Un paso que no llegó a rehacerse se declara sin medir: conserva el material original.
5. La verificación cubre **solo la fila del bombo**: es el único detector de percusión que hay y no se inventa uno para las demás filas. Las filas de caja, charles y platillo son **intención declarada, no medida**, y la UI lo dice.
6. La rejilla **no suena** por sí sola: el `Sequencer.jsx` viejo (con samples de `tonejs.github.io`) sigue retirado; la audición es la del modelo (deuda T2 sin cambios).
7. Sin instalaciones, sin cambiar el perfil SFT, sin red. Los límites (16 pasos, 4 instrumentos) salen de `config.py`.
8. Verificación: pruebas unitarias del traductor y del comparador, regresiones backend/frontend, lint/build, y **una generación real con patrón** con el resultado de la verificación medido en la salida. Si el modelo no respeta la posición de los golpes, eso se dice: la rejilla documenta la intención y la mide, no promete obediencia.

### [R20.L] Master de −14 LUFS en toda exportación de remix — corrección autorizada 2026-11-13

**Como** usuario, **quiero** que cualquier remix (completo, por región, por grupos o por secuencia) salga al mismo nivel de master que una mezcla, **para** no tener que subir el volumen a mano ni publicar una pista floja.

**Contexto:** `MixerService.export_remix` solo atenuaba el pico (`normalization: "peak attenuation only"`); las salidas nuevas medidas dieron −20,73 / −18,60 / −19,49 LUFS. Es deuda heredada (R20.L), no una regresión de R20: afecta igual a `full`, `region`, `groups` y `sequence`.

**Criterios de aceptación:**

1. `export_remix` aplica `loudnorm` a −14 LUFS (`TARGET_LUFS`) en dos pasadas con las medidas reales del PCM intermedio, y exporta el MP3 con el bitrate y la frecuencia de la configuración de remix.
2. El true peak final no supera `peak_limit_dbfs`. Si la codificación perceptual lo supera, se re-exporta desde el PCM con el master atenuado; nunca se recomprime el MP3.
3. La ficha declara la normalización real (`normalization`, `target_lufs`, `target_true_peak_dbtp`) y deja de decir «peak attenuation only».
4. Aplica a todos los ámbitos que publican con `export_remix` (`full`, `region`, `groups`, `sequence`) sin cambiar duración, tempo ni contenido.
5. Regresión con ffmpeg real: una fuente débil y una fuerte llegan a −14 LUFS (±1 LU) y con el pico dentro del límite. La escucha artística la hace el usuario.
6. **Corrección del 2026-11-17 (pico del master de conservar voz):** la mezcla que publica ese modo (`_mezclar_voz_en_base` → `MixerService.arrange_vocals`/`mix_tracks`) aplica la misma verificación que la exportación de remix: mide el true peak del MP3 final, re-renderiza desde la mezcla con la atenuación necesaria si supera `peak_limit_dbfs` (nunca recompone el MP3), declara `peak_gain_db` y retira la salida si no se puede medir o no baja del límite. Caso real que la motiva: `Animales muertos-con-voz-v1.mp3` se publicó a +0,14 dBTP. Pruebas: `test_vocal_master_peak.py` (unitaria de la corrección y con ffmpeg real).
7. **Extensión del 2026-11-17 (misma guarda en `normalize_track` y prueba real):** el master de cover/repaint acepta `peak_limit_dbfs`, mide el MP3 final y re-renderiza desde la fuente atenuado; si no baja del límite retira el temporal y el trabajo falla en vez de publicar un master saturado. Verificado con el motor real en GPU (job `fc816495…`, conservar voz, fuente de 180 s): el codificador superó el límite en las dos variantes y el guard las atenuó −0,27 y −0,38 dB; medición independiente de los MP3 publicados: −1,01 y −1,11 dBTP.
8. **Sonoridad y pico a la vez (2026-11-17, 1.3.41):** `loudnorm` apunta a `LOUDNORM_TP` (−1,1 dBTP), un margen declarado de 0,1 dB sobre `TARGET_TP`, para que el true peak del MP3 no obligue a atenuar y tirar el LUFS. Prueba real en GPU (job `e23247f7…`, conservar voz, 180 s): publicado a −13,51 / −13,86 LUFS con −1,10 / −1,09 dBTP y `peak_gain_db=+0,00` (frente a −15,49 / −1,01 de la ejecución anterior). Si el codificador aun así supera el límite, el guard atenúa y el resultado conserva el contrato de pico. La ficha del MP3 publicado lleva `peak_gain_db`, `target_true_peak_dbtp` y `published_true_peak_dbtp`.
9. **Ficha real, UI y margen por códec (2026-11-17, 1.3.42):** tercer trabajo real en GPU (job `a41c402b…`, conservar voz, 180 s) con las tres claves ya en las fichas publicadas: v1 `peak_gain_db −0,14`, `target_true_peak_dbtp −1,0`, `published_true_peak_dbtp −1,06`; v2 `−0,21 / −1,0 / −1,12`; medición independiente idéntica (−14,63 y −14,59 LUFS). `/music/library` entrega `published_true_peak_dbtp` y `peak_gain_db` (None sin ficha, nunca inventados) y la fila de BIBLIOTECA muestra «PICO … dBTP · ATENUADO … dB» solo cuando existen. El margen de 0,1 dB de R20.L.8 es empírico y **no cubre todos los códecs**: con `loudnorm TP=−1,1` y MP3 128k, dos de tres fuentes medidas quedaron por encima de −1,0 dBTP (−0,93 y −0,25) frente a −1,15 y −0,93 en 192k; el guard sigue siendo el contrato de pico y atenúa cuando el margen no basta. Los masters del proyecto se publican a 192k; los MP3 de 128k del motor no pasan por este guard (límite declarado).

### [R21] Simplificación de la mesa REMIX — 2026-11-13

**Como** usuario, **quiero** una mesa REMIX con menos bloques repetidos y menos controles muertos, **para** encontrar antes lo importante sin perder ninguna capacidad.

**Criterios de aceptación:**

1. Se conservan todas las acciones y controles actuales; la simplificación no elimina ninguna capacidad ni cambia el contrato con el backend.
2. Los parámetros del motor (guidance, pasos, lote, `use_format`) viven en **un único** bloque plegable, «REFERENCIA Y AVANZADOS»; desaparece el segundo panel a mitad del formulario. Valores vacíos siguen significando «valor de configuración» y su validación y payload no cambian.
3. La rejilla de secuencia no repite un selector de foco deshabilitado cuando el servidor declara un único foco ejecutable; los focos pendientes se siguen declarando en texto.
4. Los textos de ayuda encadenados se condensan sin perder los avisos de herencia por pista, el origen del material (bootleg) ni el coste por paso.
5. Regresión: `npm run lint`, pruebas Node del frontend y `npm run build` verdes; sin cambios de backend. PASS del tester y APPROVE del reviewer sobre los archivos completos.

### [R22] Simplificación de CREAR y MEZCLA — 2026-11-13

**Como** usuario, **quiero** que CREAR y MEZCLA no repitan el mismo aviso ni el mismo dato en dos sitios, **para** trabajar con la misma claridad que en la mesa REMIX sin perder ninguna capacidad.

**Criterios de aceptación:**

1. Se conservan todas las acciones, controles y mensajes accionables; no se elimina ninguna capacidad ni cambia el contrato con el backend.
2. En CREAR el motor caído se explica **una sola vez**, en el aviso accionable que indica el script de arranque; la etiqueta de la fila de modo queda solo para estados transitorios (reposo, iniciando, deteniendo) y no repite el estado caído.
3. En CREAR el estilo principal se ve y se quita en su único desplegable PRINCIPAL; la fila de matices solo se pinta cuando hay matices que quitar. El resumen «ELIGIDO» desaparece porque repetía los cinco desplegables de voz ya visibles.
4. En CREAR hay **un único** bloque de transparencia de lo que se envía: el plegable «VER LO QUE SE ENVÍA» con el prompt efectivo y los parámetros; se retira el párrafo duplicado del prompt efectivo.
5. En MEZCLA la colocación de trozos se explica **una sola vez**, con el plan real (número de trozos, tiempos y decisión de cuadre); desaparece el subtítulo genérico que la anticipaba. La lista de pistas se calcula una vez por render y la comparten BASE, VOZ y FUNDIR.
6. Regresión: `npm run lint`, pruebas Node del frontend y `npm run build` verdes; versión subida en `frontend/package.json` y `Musicia.exe` recompilado. PASS del tester y APPROVE del reviewer sobre los archivos completos.

### [R23] Simplificación de BIBLIOTECA y AUDIO PROPIO — 2026-11-13

**Como** usuario, **quiero** que BIBLIOTECA y AUDIO PROPIO no repitan el mismo dato ni la misma instrucción, **para** leer la lista sin ruido y con la misma claridad que las demás pestañas.

**Criterios de aceptación:**

1. Se conservan todas las acciones, contadores y mensajes; no se elimina ninguna capacidad ni cambia el contrato con el backend.
2. El número de piezas (base/voz aparte) se declara **una sola vez**, en el botón que las muestra; la cabecera solo cuenta versiones finales.
3. El juicio «PEDÍA · SALIÓ/SALE» no se pinta dos veces para la misma pista: si la ficha ya lo muestra, la medición manual solo añade el valor medido y su seguridad.
4. La comparación de tempo de la ficha se calcula **una vez** por fila y se reutiliza; sin cálculos repetidos en el render.
5. En AUDIO PROPIO la instrucción de arrastrar/soltar se escribe **una sola vez**, en la zona de subida, que además declara formatos y límite; se retira la nota duplicada de la cabecera.
6. Regresión: `npm run lint`, pruebas Node del frontend y `npm run build` verdes; versión subida en `frontend/package.json` y `Musicia.exe` recompilado. PASS del tester y APPROVE del reviewer sobre los archivos completos.

### [R24] El glosario de la app responde con el vocabulario real del motor — 2026-11-13

**Como** usuario, **quiero** que al abrir GLOSARIO vea los estilos y el vocabulario del motor, **para** poder elegir un género sin que la app diga que no hay datos cuando el archivo del modelo sí está.

**Criterios de aceptación:**

1. `GET /music/genre_glossary` responde **200** con el vocabulario real y sin errores de nombres: todo símbolo usado en el endpoint está importado en `main.py`.
2. `entry_count` se **cuenta** del archivo del modelo; no se escribe ningún total a mano.
3. Regresión backend: el endpoint devuelve `available`, `source` terminado en `genres_vocab.txt`, `entry_count` igual al número real de líneas y respeta `limit`.
4. Verificación con la **API real reiniciada**: el endpoint responde 200 y devuelve entradas del vocabulario; la suite focal del glosario queda verde.
5. Versión visible subida y `Musicia.exe` recompilado. PASS del tester y APPROVE del reviewer sobre los archivos tocados.

### [R25] REMIX sin controles ni avisos repetidos — 2026-11-13

**Como** usuario, **quiero** que la mesa REMIX tenga un solo control de BPM original y un solo aviso de análisis, **para** no leer dos veces lo mismo ni tocar campos que parecen distintos y hacen lo mismo.

**Criterios de aceptación:**

1. El bloque de **BPM ORIGINAL** (campo, botón de medición, estado de medición, error y ficha de origen) se escribe **una sola vez** y lo comparten «por pistas» y «secuencia»; solo cambian la etiqueta accesible y la frase de qué hacer con el valor.
2. Las etiquetas accesibles se conservan (`BPM original de las pistas`, `BPM original de la secuencia`) para no romper las sondas de UI existentes.
3. El estado del análisis se pinta **una sola vez**: en «por pistas» sin pistas separadas se muestra el aviso de espera, y no además el estado genérico.
4. «Qué hacer» no admite elegir una acción mientras el servidor no ha declarado sus capacidades: el selector espera deshabilitado a que carguen.
5. Sin cambios de capacidad, de contrato ni de payload: mismas acciones, mismos campos y mismo backend.
6. Regresión: `npm run lint`, pruebas Node del frontend y `npm run build` verdes; versión subida en `frontend/package.json` y `Musicia.exe` recompilado. PASS del tester y APPROVE del reviewer sobre los archivos completos.

### [R26] Un corte del motor no cierra el análisis de fuente — corrección 2026-11-13

**Como** usuario, **quiero** que un análisis ya iniciado no se pierda porque un sondeo del motor falle un instante, **para** no repetir el análisis ni leer un traceback de transporte.

**Contexto (fallo real):** job `2ad7bd2f698240d6965cbfbad24e1bfa` («Arroja la bomba»). El sondeo del análisis llamaba a `/query_result` con `check_alive=True` (el valor por defecto), así que hacía `/health` antes de cada sondeo. A las 15:07:41, mientras el motor cargaba el modelo, ese chequeo no respondió, `_request` lo tomó por caído y lanzó `ensure_local.ps1`: el motor que estaba analizando fue reemplazado y la tarea encolada se perdió. El siguiente sondeo recibió `ReadError('')` y el job murió con `MusicEngineError: El motor ACE-Step no responde (/query_result): ReadError: ReadError('')`. Es exactamente la regla que ya se fijó el 2026-10-18 para `status()` (`check_alive=False`) y que el análisis reintrodujo.

**Criterios de aceptación:**

1. [x] El sondeo del análisis usa `check_alive=False`: no ejecuta `/health` ni reinicia el motor por su cuenta.
2. [x] Una conexión keep-alive cerrada (`ReadError`/`RemoteProtocolError`/`WriteError`) en un sondeo se reintenta una vez reabriendo el cliente; `/release_task` **no** se repite (podría crear la tarea dos veces).
3. [x] Un corte de transporte durante el análisis no cierra el job: se reintenta hasta `source_analysis.timeout_seconds`; un fallo real del motor sigue fallando.
4. [x] La espera de una generación conserva su contrato: comparte la clasificación de corte (`poll_interrupted`) sin cambios de comportamiento.
5. [x] Regresión: `test_analysis_poll_skips_health_and_survives_a_broken_connection`, `test_analysis_still_fails_on_a_real_engine_error`, `test_read_error_on_poll_reconnects_and_retries_without_restart` y `test_read_error_on_submit_is_not_retried`; suite backend **529 tests, OK (3 omitidos), exit 0**.

**Límites:** si el motor se reinicia de verdad (supervisor), su tarea encolada se pierde y el análisis puede esperar hasta el timeout. No se reenvía sola ni se inventa un resultado.

### [R27] El master de remix no falla por medidas fuera del rango de `loudnorm` — corrección 2026-11-13

**Como** usuario, **quiero** que una exportación de remix cuyo intermedio sube por encima del fondo de escala se masterice igual, **para** no perder el trabajo por un detalle de la herramienta de normalización.

**Contexto (fallo real, suite roja en `HEAD`):** 10 pruebas de `test_remix_recovery.DownloadedRemixTest` fallaban con `Error applying option 'measured_I' to filter 'loudnorm': Result too large`. El intermedio medía `input_i = 11.15` LUFS (PCM flotante por encima de 1.0 al mezclar grupos) y el silencio mide `-inf`. El filtro solo acepta `measured_I` de **-99 a 0** (`ffmpeg -h filter=loudnorm`), así que la segunda pasada fallaba y con ella la exportación completa. Las 10 fallas se reprodujeron con el código de `HEAD` sin los cambios de R26 (`logs/fix-analysis-readerror-20261113/head-remix-recovery.log`): no las introdujo esta corrección.

**Criterios de aceptación:**

1. [x] Los datos de la primera pasada se reutilizan **solo** si son finitos y caben en el rango declarado por el filtro (`LOUDNORM_MEASURED_RANGES`, sin números mágicos sueltos).
2. [x] Si no caben, se masteriza en **una pasada** y `loudnorm` mide él mismo; el audio real no se toca ni se recorta para que encaje.
3. [x] Un pico no finito (silencio) falla con un mensaje real de medición («No se pudo medir el pico del intermedio de remix»), no con un error de opciones de ffmpeg.
4. [x] Regresión: intermedio a 1.6 de amplitud exporta y queda en **-14 LUFS ±1** con pico dentro del límite; intermedio silencioso falla con medición. `test_pending_audio_contracts` + `test_remix_recovery` verdes (47 tests focalizados, exit 0).
5. [x] `normalize_track` y `mix_tracks` conservan su contrato y usan la misma guarda.

### [R28] Rejilla de batería en «Cambiar por pistas» — implementado 2026-11-13 (1.3.8)

**Como** usuario, **quiero** marcar la rejilla opcional de batería cuando la fila BATERÍA está en transformar dentro de «Cambiar por pistas», **para** pedir el ritmo con los mismos 16 pasos que ya uso en Secuencia, sin cambiar de acción.

**Por qué:** hoy la rejilla solo existe en Secuencia. La acción Por pistas sí transforma la batería, pero solo acepta texto libre. El plan completo está en `spec/08-REJILLA-BATERIA-POR-PISTAS.md` y requiere aprobación antes de codificar.

**Criterios de aceptación (implementados):**

1. [x] La rejilla se ofrece únicamente en la fila `drums` y solo con la acción `transform`; en conservar, quitar o en cualquier otra fila no se muestra ni se acepta. Los grupos, pasos, instrumentos y etiquetas proceden de configuración/capacidades, no de listas en React.
2. [x] Contrato propuesto: `patterns: {"drums": {...}}` con la misma forma y validación que `SequencePattern`. Un grupo desconocido, un patrón mal formado o un patrón para un grupo no transformado se **rechazan con error explícito**, no se ignoran.
3. [x] El patrón se traduce al inglés con el constructor de `[R20.F]` y se antepone al caption de la pista de batería; no pasa por el traductor de estilo. Preview y ejecución usan el mismo constructor y el texto exacto se ve antes de enviar. Sin patrón o vacío no se añade texto.
4. [x] El bombo se mide sobre la **salida final publicada** (`measurement_stage=final_output`), en toda la pista; caja, charles y platillo son intención declarada. Si no se puede medir, se declara sin medir. No se promete obediencia del modelo ni condicionamiento temporal.
5. [x] Reutiliza la separación de grupos existente y su firma; el patrón entra en la firma para no reutilizar material como si no hubiera patrón.
6. [x] Sin instalaciones, sin cambiar el perfil SFT/50/9/lote2/thinking/use_format ni el master −14 LUFS. Verificación: unitarias de contrato/caption/medición, lint/build, y una generación GPU real con patrón verificada por ffprobe y ficha; escucha artística del usuario. PASS del tester + APPROVE del reviewer antes de cerrar.

### [R20.B] Trae tus stems — el material real

**Como** usuario, **quiero** subir mis stems (voz, batería, bajo, acompañamiento) en vez de una canción terminada, **para** hacer un remix de verdad con material original y sin pérdida de separación.

**Criterios de aceptación:**

1. Se pueden subir varios audios y **asignarlos a una pista** (`vocals`, `drums`, `bass`, `other`), incluso sin los cuatro.
2. La mezcla conserva el material tal cual; `transform` sobre un stem usa **ese stem** como fuente del motor, no una canción remezclada de la que hay que volver a separar.
3. La ficha de cada salida declara el **origen del material**: `stems_del_usuario` o `separado_de_mezcla`.
4. Con stems del usuario, cambiar el género de un stem (por ejemplo, la batería) es una operación real de motor y deja el resto intacto.
5. Sin red, sin publicación, sin instalar modelos. Los stems del usuario son su material y su responsabilidad.

### [R20.C] Origen del material declarado y encaje del bootleg

**Como** usuario, **quiero** saber si lo que obtuve es un remix con mis stems o un bootleg hecho con una canción terminada, **para** saber qué puedo publicar y cómo se llama a lo que he hecho.

**Criterios de aceptación:**

1. La ficha de cada salida registra `material_origin` (`stems_del_usuario` | `separado_de_mezcla`), la traza del material y el tipo de tarea del motor. Visible en BIBLIOTECA y en la comparación A/B.
2. La entrada de REMIX dice en una línea qué va a pasar con el material (separar o usar tus stems), sin jerga.
3. Las acciones de bootleg existentes (`INSTRUMENTAL`, `ACAPELLA`, `LOOP`, `MEDIO/DOBLE TIEMPO`, `FORZAR TEMPO`, `CROSSFADE`, mezcla de dos temas) quedan **agrupadas** bajo un bloque bootleg en la UI, sin cambiar su comportamiento ni sus contratos DSP.
4. Documentación: la Épica F ya se llama «Mezcla y remixes (bootlegs)»; se declara en `spec/07` que **sin stems del autor el resultado es un bootleg** y que la app no autoriza ni distribuye. Se anota que la diferencia entre bootleg y remix oficial es de derechos y de calidad del material, no de herramienta.
5. No se promete monetización, publicación oficial ni autorización; no se implementa ninguna función de subida a plataformas.

**Decisiones del usuario (2026-11-12), ya tomadas:**

1. **R20.B entra en esta historia**, no queda para una fase posterior: se pueden subir stems propios y asignarlos a pista.
2. **La palabra «bootleg» aparece en la UI y en la ficha**: la entrada de REMIX declara qué pasa con el material y cada salida registra su origen.
3. **8 pasos por defecto, hasta 16 como máximo absoluto.**
4. **Se puede parar en cualquier paso** y conservar lo ya generado. El coste (una llamada al motor por paso) se declara en la UI antes de empezar.

**Contrato de API (para que frontend y backend no diverjan):**

- `POST /music/remix/project` y `POST /music/remix/preview` admiten `scope: "sequence"` con `steps: [{ "index": int, "enabled": bool, "focus": "todo", "prompt": str }]`. El número de pasos sale de `GET /music/remix/capabilities` (`sequence.default_steps` = 8, `sequence.max_steps` = 16); el cliente no manda el máximo. El resto del contrato actual (`source_name`, `source_kind`, `lyrics`, `instrumental`, `seed`, `reference_name`, parámetros del motor) se conserva, y `source_bpm` se acepta **solo** en este ámbito, como el tempo con el que se reparten los pasos.
- El servidor **reparte los pasos en la línea de tiempo** (compases completos según el tempo) y **no acepta que el cliente invente los intervalos**: el cliente manda orden e intención, el servidor calcula tiempos. Sin tempo fiable (ni medido ni revisado a mano) la secuencia se **rechaza con un aviso**; con compases insuficientes para los pasos pedidos, también.
- `GET /audio/remix/ai/{job_id}` devuelve el trabajo con `steps: [{ "index", "start", "end", "focus", "prompt", "enabled", "status", "engine_task_id", "duration_seconds", "warning" }]`, donde `status` va de `pending` a `running` a `done` (o `kept` si el paso está apagado o no llegó a tiempo). Ese es el progreso real por paso que ve la UI.
- `POST /music/remix/project/{job_id}/stop` pide parar la secuencia: se entrega lo hecho hasta el paso actual y los siguientes conservan el material original.
- Al terminar (o al parar), la salida se publica en BIBLIOTECA con la ficha de siempre **más** `material_origin` (`stems_del_usuario` | `separado_de_mezcla`), `steps` (qué hizo cada paso) y `partial`/`stopped_at_step` cuando quedó a medias.

**Límites declarados:** esta historia no habilita `lego`/`extract`/`complete` ni instala `acestep-v15-base`; no cambia el perfil SFT (50 pasos, guidance 9, lote 2, LM 0.6B, thinking/use_format off); no altera T9–T12, R19 ni el alcance de B9c; no cierra R9/R10/B6/B7 ni la escucha artística.

## [R19] Por pistas alarga repitiendo material real, no generando música nueva - aprobado 2026-10-24

**Estado**: correcciones técnicas verificadas el 2026-10-26; escucha `PENDING_USER`. Decisión del usuario 2026-10-24 (ask_user): «Repetir material real». El 2026-10-26 autoriza solucionar los hallazgos de la revisión: transiciones, reloj incierto, recorte tras DSP, lote avanzado y regresiones de UI/glosario/prompt efectivo. Nuevos **PASS del tester + APPROVE del reviewer**, suite backend 452 tests sin fallos (2 omitidos), frontend 77/77, lint/build, UI/API reales y E2E GPU sobre extracto de «Animales muertos». Evidencias: `logs/fix-review-20261026/tester-final.json`, `reviewer-final.md`, `gpu-e2e.json` y `memory.md`. No acredita fidelidad artística ni cierre integral R9/R10/B6/B7. Evidencia inicial de los fallos: `logs/review-state-20261026/`.

**Contexto**: diagnóstico con código real (`remix_project.py:226`, `timeline_plan`) el 2026-10-24: en Por pistas, una duración mayor que la natural elige `continue_bed`, que genera música NUEVA con el motor (repaint de trozos de hasta 90 s condicionados solo a 10 s de solape + el prompt). El oído del usuario acusa el resultado como «pegado»: el tramo extra no continúa la canción, improvisa al estilo. R16 (2026-10-16) eligió ese método; el usuario lo sustituye hoy tras oír el resultado real. El sistema ya tiene verificado el método alternativo `MixerService.extend_timeline` (`repeat_crossfade`): repite material REAL del audio con fundidos, alineado al compás cuando hay BPM (mecanismo B6, usado ya en el fallback de canción entera).

**Decisión**: en Por pistas (y su derivada de canción completa), la ampliación pasa de `continue_bed` a `repeat_crossfade`:
- Sin recorte marcado: se repite la canción entera (0..natural) hasta la duración pedida, con transiciones.
- Con recorte marcado: se repite ese intervalo (el recorte deja de «entrar una vez» sobre música generada; R16 queda sustituido en este punto).
- Con BPM: repetición alineada al compás (`beat_clock`), como ya hace `extend_timeline`.
- Si el reloj de tempo no está acreditado (mezcla `uncertain_at_mix`), se repite SIN alineación de compás, con el aviso honesto existente de tempo sin garantizar; no se inventa un reloj.
- El motor NO se usa para ampliar (determinista, sin GPU extra, sin sorteo de LM). La maquinaria de continuación B8/B8b se conserva en el código sin activarse en esta ruta.
- Aviso de mesa y ficha describen el método elegido (repetir partes), no «continuar la base».

**Criterios de aceptación**
- [x] `timeline_plan`/`apply_groups_mix_tempo` con scope groups y expansión devuelven `method=repeat_crossfade` con `mapped_repeat` completo (sin recorte) o el intervalo marcado.
- [x] `extend_timeline` alarga hasta la duración pedida respetando `timeline_min_repeat_seconds`, `timeline_max_repetitions` y las transiciones de config (cero umbrales nuevos en código).
- [x] Con BPM y reloj verificado: costuras alineadas al compás (`seam_method=beat_clock_aligned`); sin reloj: costura por crossfade simple y aviso existente, sin fallo del trabajo.
- [x] El recorte marcado se repite tantas veces como haga falta hasta la duración pedida; sin recorte se repite la canción entera.
- [x] Duración final verificada con ffprobe dentro de tolerancia; sin silencio de relleno.
- [x] Regresiones: trabajos Por pistas sin expansión intactos; R17 conserva su contrato de entrega; suites verdes + lint/build.
- [x] E2E real con GPU: Por pistas ampliada, MP3 verificado, medición de la cola (el tramo extra es material del original, comprobable por comparación espectral con la región repetida) y escucha `PENDING_USER`.
- [x] tester PASS + reviewer APPROVE; bitácora en memory.md.

**Evidencia y límite de la cola (2026-10-26)**: extracto real de 20 s de la fuente del usuario, batería transformada y otros grupos conservados/quitados; después se repite la mezcla creada hasta 35 s. El PCM de la cola coincide exactamente con esa mezcla y el coseno espectral tras MP3 es 0,9999979479. No se afirma que la batería transformada sea idéntica a la grabación original ni que el estilo esté aprobado de oído. Audio: `backend/outputs/verificacion-r19-gpu-85f9b028.mp3`; job `91b76209f58b4be1ad0198916d795353`.

## [R21] Elegir con la onda el tramo que escucha IDENTIFY — pedido y aprobado 2026-11-16

**Petición:** «¿no se puede decidir qué trozo de la subida se muestrea para IDENTIFY?»; al elegir la forma, «con la onda, como cuando repites». Aprobado el tope de **240 s por análisis** (`source_analysis.max_seconds`).

**Decisión:** se reutiliza el `Waveform` de remix (picos reales de `/audio/peaks`, dos marcadores arrastrables) bajo la fila de la subida, tras el botón ONDA. El tramo elegido viaja como `region_start`/`region_end` en `POST /music/remix/analyze`, igual que en repaint. Sin tocar la onda, el análisis automático no cambia (tema entero o su centro). Si el tramo supera el tope, se analiza desde su inicio hasta el tope y el resultado lo declara (`truncated`); la UI muestra siempre el rango realmente escuchado (`Oído: 0:30–4:30 de 3:09`), fuera del texto de COPIAR.

- [x] El tramo forma parte de la firma de caché: dos zonas del mismo audio son dos análisis distintos.
- [x] Un tramo invertido, vacío, negativo o posterior al final se rechaza con mensaje real; nunca se sustituye en silencio.
- [x] `_make_clip` respeta inicio y fin elegidos, corta al tope y devuelve `start`, `end`, `source_duration` y `truncated`; probado con audio real de 3 s y con el recorte exportado medido.
- [x] La traducción al motor no cambia: el análisis sigue siendo `full_analysis_only` con `use_cot_caption` intacto y sin `use_format`.
- [x] Regresiones backend (`test_source_understanding` 16/16), frontend 114/114, ESLint y build verdes.
- [x] El resultado declara ANTES de la descripción qué parte se describió y quién lo decidió (2026-11-17): con tramo elegido `TRAMO ELEGIDO 0:30–1:30 · DESCRIPCIÓN DE ESE TROZO`; sin tramo `TEMA COMPLETO · OÍDO 0:00–3:09 de 3:09`; con recorte del tope añade `· recortado al máximo`. El rango es `analysis_range` del backend, nunca el pedido. `identifyScopeReading` en `frontend/src/identify_reading.js` (sustituye a `analyzedRangeReading`), etiqueta visible en la UI de SUBIR.
- [x] Marca visible del tramo elegido (2026-11-17, «cuando está seleccionado en ONDA debería coger ese trozo, o se debe marcar de alguna manera»): bajo la onda aparece `TRAMO MARCADO 0:30–1:30 · IDENTIFY describirá ese trozo` (o `0:00–FINAL` si el marcador final va al último segundo) y el botón pasa a `IDENTIFY · TRAMO` mientras haya tramo elegido. `markedRegionReading` y `formatClock` en `identify_reading.js`; sin tramo la fila y el botón vuelven al automático.
- [x] Verificación real con el motor sobre una pista del usuario (tramo elegido + rango declarado): ejecutada el 2026-11-17 12:2x con el stack arrancado; job `381fbc7ff57e48788bd8b49c2419eb1a`, tramo pedido 60–90 s de `49a33fd0-Y2Mate.is - ADRIN MILLS - 240 INTRO 2.mp3` (189,243 s), `analysis_range` devuelto start=60 end=90 truncated=False y caption del trozo («An energetic and driving Italo-disco instrumental intro…», género `Italo-disco`). La descripción corresponde al tramo elegido.
- [ ] Escucha del usuario de la descripción del tramo en la ventana: pendiente de su lectura artística.

## [R22] ⓘ con información al pasar el ratón en todos los sitios con prompt — pedido 2026-11-17

**Petición:** «Debes poner el icono de la I circulada con la info en todos los lugares donde se pueda poner prompt. En lugar de desplegable. La I debe ser con info de hover cuando pasas por encima.»

**Decisión:** componente `frontend/src/components/InfoHint.jsx` (lucide `Info`, 13 px; tooltip CSS `group-hover`/`group-focus-within`, visible también con teclado). Sustituye a los desplegables `<details>ⓘ</details>` de CREAR (`Composer.jsx`), prompt del remix y texto por pista (`RemixWorkspace.jsx`) y texto por paso (`RemixSequence.jsx`). Se añade donde hoy no había nada, con el texto del montaje real: `VoiceBackingPanel.jsx` (separar voz → base nueva con el texto al tempo del tema → cuadrar voz sobre la base y mezclar; la letra no se usa) y `RemixIAPanel.jsx` (instrumental nuevo desde el texto; no escucha el original, solo su duración; resultado aparte en BIBLIOTECA).

**Guía única (2026-11-17, «debe ser único en toda la app y según cómo lo entienda el modelo»):** el contenido de la guía del prompt vive en `frontend/src/prompt_guide.js` como dato y lo enseña `PromptGuide.jsx` con el mismo `InfoHint` en TODOS los sitios con prompt: CREAR, remix general, por pista, por paso de secuencia, voz+base y acompañamiento nuevo. La guía declara qué entiende el modelo (género/estilo, instrumentos, BPM, energía, textura, estructura), que el español se traduce y se muestra antes de enviar, palabras útiles, un ejemplo montado y que no entiende mezcla. Los ⓘ de montaje de operación (voz y acompañamiento) son información distinta y se conservan al lado.

**IDENTIFY en formato del modelo (2026-11-17, «el que da la descripción debe hacerlo como para que lo entienda el modelo», 1.3.37):** la descripción cruda del LM no usa el vocabulario del motor (p. ej. dice «electronic drum machine» y no «distorted kick»; el SFT sigue el texto literal — evidencia en `AM222-base-v1.ficha.json`). La descripción que IDENTIFY muestra y COPIAR copia ES el prompt montado (`identifyModelPrompt`: género del glosario del motor + descripción); el botón aparte COPIAR PARA EL MODELO de 1.3.36 se retira por redundante. Para instrumentos que el LM no cita, la guía del prompt (palabras útiles) los añade a mano.

- [x] Los cuatro desplegables ⓘ existentes pasan a ⓘ con hover; el contenido informativo se conserva íntegro.
- [x] Voz+base y Acompañamiento nuevo ganan el ⓘ con el montaje declarado en `backend/main.py` (`_modo_conservar_voz`) y en el panel; sin números mágicos.
- [x] Unificación en TODA la app (2026-11-17, «lo quiero igual en toda la app»): los `why` visibles de `StyleEnglish.jsx` (remix por pistas y por prompt) y de `EffectivePreview.jsx` (envío efectivo en CREAR, remix, voz y acompañamiento) pasan a ⓘ con hover; los dos párrafos explicativos del workspace (herencia de pistas y estilo común en la secuencia) también. En `EffectivePreview` el clic sobre ⓘ no despliega el JSON (`stopPropagation`). En Voz+base el why deja de decir «pulsar REMIX» y nombra su botón real.
- [x] Guía única del prompt (2026-11-17): `prompt_guide.js` + `PromptGuide.jsx` en los 6 sitios con prompt; guía como dato, sin versiones sueltas.
- [x] COPIAR PARA EL MODELO en IDENTIFY (2026-11-17): género del glosario + descripción, con evidencia en la ficha `AM222-base-v1.ficha.json` de que el prompt viajaba intacto y el fallo era el vocabulario del texto, no el montaje.
- [x] La descripción de IDENTIFY ya nace en formato del modelo (1.3.37): lo mostrado = lo copiado = lo pegable; sin sufijo «Género: » ni botón duplicado.
- [x] Frontend 116/116, ESLint y build verdes; las utilidades del tooltip quedan en el CSS servido.
- [ ] Verificación de hover y legibilidad en la ventana real (Electron) y lectura del usuario: pendiente; no se acredita por los tests.

### [R29] Vocabulario único, cover estirado y avisos de traducción — 1.3.96–1.3.98 (2026-12-09/10)

**Como** usuario, **quiero** que el prompt use solo el vocabulario del modelo, que el cover respete el BPM pedido cuando sea posible y que la app avise si el traductor puede haber cambiado el sentido, **para** dejar de componer con descripciones propias y no ocultar la ruta efectiva.

**Decisiones y criterios implementados:**
- [x] Vocabulario único (1.3.97): el GLOSARIO sirve las líneas literales de `genres_vocab.txt`; no hay lista curada ni descripciones editoriales. `include_descriptions`/`exclusion_source` se aceptan por compatibilidad y se ignoran; `applied_descriptions` siempre vacío. El texto libre del usuario, sus detalles traducidos y los controles BPM/tono/duración se conservan.
- [x] Cover con tempo (1.3.96): en modo voz con base `cover`, si el BPM objetivo difiere del medido y la ratio cae dentro de `generation.vocal_base_cover_stretch_max_ratio` (1.35), el instrumental separado se estira con `atempo` antes del cover; la ratio se declara en pasos, job y ficha. Fuera del límite se publica al tempo de la fuente, marcado.
- [x] Avisos de traducción (1.3.98): las correcciones y los avisos viven solo en `backend/style_term_fixes.json` (`corrected_terms`/`suspect_terms`); `translation_warnings()` los expone en `/music/enhance_prompt` y en el preview de remix, sin bloquear. Solo se aplican con origen español; una caption inglesa no se reescribe.
- [x] Verificación: suites backend 659 (3 omitidos) y frontend 129/129, lint/build verdes al 2026-12-16; evidencia en `logs/suite-20261216.log`, `logs/suite-20261210-traductor.log` y `logs/test-20261209-cover-stretch.log`.
- [ ] Límites declarados: no hay generación GPU nueva con el estirado del cover ni escucha; el vocabulario único no se ha probado con GPU; «al fondo» puede perderse sin aviso en alguna segmentación y una forma no catalogada solo se caza si coincide con `suspect_terms`.


### [R30] Exportar para DAW (stems WAV + MIDI aproximado) — 1.3.107 (2026-12-17)

**Hecho (MVP):** botón "EXPORTAR DAW" en BIBLIOTECA (acción por pista). El backend crea un trabajo asíncrono (`POST /audio/export-daw`, sondeo `GET /audio/export-daw/{job_id}`) que genera un ZIP descargable en `outputs/` con:
- `stems/` WAV separados con Demucs (`htdemucs`, 4 pistas: vocals/drums/bass/other).
- `midi/` transcripción por stem melódico con Basic Pitch (`bass.mid`, `other.mid`, `vocals.mid`); la batería se entrega como WAV (no se fuerza MIDI de batería). El MIDI es **transcripción aproximada** (audio→notas), no notas originales del modelo.
- `metadata.json` (fuente, BPM/tonalidad de ficha si existen, duración, modelos usados, aviso de aproximación).

**Límites:** no genera proyectos propietarios (.flp/.als). Calidad MIDI variable (mejor en bajo/melodía clara; mezclas densas/sintetizadores pueden dar notas extra/faltantes). Requiere `backend/basicpitch-venv` (Basic Pitch/TensorFlow) y `backend/demucs-venv`; si falta, el endpoint de estado/ejecución lo reporta. Sin escucha/validación musical automática.
