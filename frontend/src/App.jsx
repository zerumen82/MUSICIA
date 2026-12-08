import React, { useEffect, useRef, useState } from 'react';
import { AudioWaveform, Library as LibraryIcon, FileUp, SlidersHorizontal, LogOut, Loader2 } from 'lucide-react';
import Composer from './components/Composer';
import Library from './components/Library';
import Uploads from './components/Uploads';
import MixLab from './components/MixLab';
import { api, JOB_POLL_INTERVAL_MS } from './api';
import { movingPercent } from './desk_phase';
import { headerWatchText, latestJob, runningJob } from './header_job';
import ProcessLogs from './components/ProcessLogs';

// Nota: el Mixer decorativo original se sustituye por MixLab (mezcla real
// vía POST /audio/mix).
const TABS = [
  { id: 'composer', icon: AudioWaveform, label: 'CREAR', hint: 'canciones IA' },
  { id: 'uploads', icon: FileUp, label: 'REMIX', hint: 'tu audio + remix' },
  { id: 'mix', icon: SlidersHorizontal, label: 'MEZCLA', hint: 'base + voz cantada' },
  { id: 'library', icon: LibraryIcon, label: 'BIBLIOTECA', hint: 'tus MP3' },
];

const POLL_HEALTH_MS = 10000;

function App() {
  const [tab, setTab] = useState('composer');
  const [engine, setEngine] = useState({ checked: false, ok: false, idle: false });
  const [models, setModels] = useState(null);
  const [activeJob, setActiveJob] = useState(null);
  const [recentJob, setRecentJob] = useState(null);
  const [logsOpen, setLogsOpen] = useState(false);
  const activeJobRef = useRef(null);
  // App sondea los trabajos UNA vez cada 3 s: la barra de la cabecera y
  // el refresco de BIBLIOTECA/MEZCLA. CREAR no pinta esa cola.
  // Cada vez que cambia lo que hay en outputs/, BIBLIOTECA se recarga sola
  // (huella del servidor, spec/02 [R1]: cubre trabajos encadenados, mezclas
  // DSP síncronas y borrados, que no pasan por la cola de jobs).
  const [libraryTick, setLibraryTick] = useState(0);
  const libraryVersionRef = useRef(null);
  const uploadsVersionRef = useRef(null);
  // Último tick lanzado de cada sondeo: una respuesta lenta y vieja no puede
  // pisar el estado que dejó una más nueva.
  const jobsTickSeq = useRef(0);
  const healthTickSeq = useRef(0);

  useEffect(() => {
    const coordinatePlayback = (event) => {
      if (!(event.target instanceof HTMLMediaElement)) return;
      document.querySelectorAll('audio').forEach((player) => {
        if (player !== event.target) player.pause();
      });
    };
    document.addEventListener('play', coordinatePlayback, true);
    return () => document.removeEventListener('play', coordinatePlayback, true);
  }, []);

  // El número de versión sale del package.json (no hay copia escrita a mano):
  // se ve en la barra superior y en el título de la ventana.
  useEffect(() => { document.title = `Musicia ${__APP_VERSION__}`; }, []);

  useEffect(() => {
    activeJobRef.current = activeJob;
  }, [activeJob]);

  useEffect(() => {
    let alive = true;
    const check = async () => {
      const seq = ++healthTickSeq.current;
      const health = await api.engineHealth();
      if (!alive || seq !== healthTickSeq.current) return false;
      const lifecycle = health?.engine_lifecycle;
      if (lifecycle?.state === 'idle') {
        setEngine({ checked: true, ok: false, idle: true });
        setModels(null);
        return false;
      }
      if (lifecycle?.state === 'error') {
        setEngine({ checked: true, ok: false, idle: false, error: lifecycle.error });
        setModels(null);
        return false;
      }
      if (['starting', 'stopping', 'reconciling'].includes(lifecycle?.state)) {
        setEngine({
          checked: true,
          ok: false,
          idle: false,
          starting: lifecycle.state !== 'stopping',
          stopping: lifecycle.state === 'stopping',
        });
        return false;
      }
      if (health?.engine?.reachable) {
        setEngine({ checked: true, ok: true, idle: false });
        return true;
      }
      // Sin respuesta, motor ocupado o canción en curso: no se pinta apagado.
      if (health?.engine?.unknown || health?.engine?.busy || activeJobRef.current) return false;
      setEngine({ checked: true, ok: false, idle: false });
      return false;
    };
    // Modelo y VRAM se refrescan con el mismo ritmo que la salud: un VRAM
    // congelado en el arranque mentiría durante una generación.
    const loadModels = () => {
      api.musicModels().then((info) => {
        if (!alive || !info) return;
        setModels(info);
      }).catch(() => {});
    };
    const refresh = async () => {
      if (await check()) loadModels();
    };
    refresh();
    const t = setInterval(refresh, POLL_HEALTH_MS);
    return () => { alive = false; clearInterval(t); };
  }, []);

  useEffect(() => {
    let alive = true;
    const tick = async () => {
      const seq = ++jobsTickSeq.current;
      try {
        const data = await api.musicJobs();
        const feed = data.items ?? [];
        const active = runningJob(feed);
        if (!alive || seq !== jobsTickSeq.current) return;
        // Un MP3 nuevo o borrado cambia la huella: avisar a BIBLIOTECA.
        const version = data.library_version ?? null;
        const prevVersion = libraryVersionRef.current;
        const uploadsVersion = data.uploads_version ?? null;
        const prevUploadsVersion = uploadsVersionRef.current;
        libraryVersionRef.current = version;
        uploadsVersionRef.current = uploadsVersion;
        setActiveJob(active ?? null);
        setRecentJob(latestJob(feed));
        if ((prevVersion !== null && version !== prevVersion)
          || (prevUploadsVersion !== null && uploadsVersion !== prevUploadsVersion)) setLibraryTick((t) => t + 1);
      } catch {
        // Un fallo de red no borra la fase que ya se estaba viendo.
      }
    };
    void tick();
    const timer = setInterval(tick, JOB_POLL_INTERVAL_MS);
    return () => { alive = false; clearInterval(timer); };
  }, []);

  const headerJob = activeJob ?? recentJob;
  const headerPercent = movingPercent(activeJob?.phase, activeJob?.progress_ratio);
  const headerText = headerWatchText(headerJob, activeJob ? headerPercent : null);
  const headerFailed = headerJob?.status === 'failed' || headerJob?.status === 'cancelled';

  return (
    <div className="app-container">
      {/* ===== NAV LATERAL ===== */}
      <aside className="relative z-10 w-[230px] shrink-0 h-full flex flex-col px-4 py-5 border-r border-[var(--line)] bg-[var(--surface)]">
        {/* Marca */}
        <div className="flex items-center gap-2.5 px-2 mb-7">
          <div className="w-8 h-8 rounded-[4px] bg-[var(--acc)] flex items-center justify-center shadow-[0_0_16px_rgba(184,255,41,0.35)]">
            <AudioWaveform className="text-[#0c0f04]" size={16} strokeWidth={2.5} />
          </div>
          <div>
            <h1 className="text-[13.5px] font-extrabold tracking-tight leading-none">MUSICIA</h1>
            <span className="label text-[11px] mt-0.5 block">estudio local</span>
          </div>
        </div>

        {/* Canales */}
        <nav className="space-y-1">
          {TABS.map(({ id, icon: Icon, label, hint }) => (
            <button key={id} type="button" data-nav={id} aria-pressed={tab === id} onClick={() => setTab(id)} className={`nav-item ${tab === id ? 'active' : ''}`}>
              <Icon size={14} strokeWidth={2.2} />
              <span className="flex flex-col leading-tight flex-1">
                <span>{label}</span>
                <span className="text-[11px] text-[var(--faint)] font-sans tracking-normal">{hint}</span>
              </span>
              {tab === id && <span className="w-1.5 h-1.5 rounded-full bg-[var(--acc)] shadow-[0_0_6px_var(--acc)]" />}
            </button>
          ))}
        </nav>

        {/* SALIR apaga motor y API y cierra el proceso. No hay diálogo. */}
        <button
          onClick={() => {
            // Ãšnica salida: apaga UI + API + motor. La X de la ventana no hace nada.
            if (window.musica?.exit) window.musica.exit('stop-all');
          }}
          className="nav-item mt-4 hover:!text-red-300 hover:!border-[rgba(255,92,92,0.4)]"
          title="Salir de Musicia"
        >
          <LogOut size={14} strokeWidth={2.2} />
          <span>SALIR</span>
        </button>

        {/* Estado del motor (real, con polling) */}
        <div className="mt-3 px-1">
          <div className="panel-2 px-3 py-2.5 flex items-center gap-2.5">
            {engine.starting || engine.stopping
              ? <Loader2 size={13} className="shrink-0 text-[var(--acc)] animate-spin" aria-label={engine.stopping ? 'Deteniendo motor' : 'Conectando con el motor'} />
              : <span
                className={`w-2 h-2 rounded-full shrink-0 ${
                  !engine.checked
                    ? 'bg-[var(--faint)]'
                    : engine.ok
                      ? 'bg-[var(--acc)] shadow-[0_0_8px_var(--acc)]'
                      : engine.idle
                        ? 'bg-[var(--faint)]'
                        : 'bg-[var(--err)]'
                }`}
              />}
            <span className="mono text-[11px] tracking-[0.1em] uppercase text-[var(--muted)] leading-tight">
              <span className="block">
                {!engine.checked
                  ? 'MOTOR'
                  : engine.ok
                    ? 'MOTOR ACTIVO'
                    : engine.idle
                      ? 'MOTOR EN REPOSO'
                      : engine.stopping
                        ? 'DETENIENDO EL MOTOR · ESPERA'
                        : engine.starting
                          ? 'CONECTANDO CON EL MODELO · ESPERA'
                        : 'ERROR DEL MOTOR'}
              </span>
              {models ? (
                <span className="block normal-case tracking-normal text-[var(--faint)]">
                  {[models.loaded || models.configured, models.loaded_lm]
                    .filter(Boolean)
                    .join(' · ')}
                  {Number.isFinite(models.vram_free_mb) && models.vram_free_mb > 0
                    ? ` · VRAM ${models.vram_free_mb} MB`
                    : ''}
                  {models.remix_model && models.remix_model !== models.loaded
                    ? <span className="block">remix: {models.remix_model}</span>
                    : null}
                </span>
              ) : null}
            </span>
          </div>
        </div>
      </aside>

      {/* ===== ZONA DE TRABAJO ===== */}
      <div className="relative z-10 flex-1 min-w-0 h-full flex flex-col">
        {/* Barra superior tipo transport */}
        <header className="h-12 shrink-0 flex items-center justify-between px-7 border-b border-[var(--line)] bg-[var(--surface)]">
          <div className="flex items-center gap-3">
            <span className="label">{TABS.find((t) => t.id === tab)?.label}</span>
            <span className="text-[var(--faint)] mono text-[11px]">/</span>
            <span className="mono text-[11px] text-[var(--muted)]">{TABS.find((t) => t.id === tab)?.hint}</span>
            <button type="button" onClick={() => setLogsOpen(true)}
              className="mono text-[10.5px] tracking-[0.12em] text-[var(--muted)] bg-transparent p-0 cursor-pointer hover:underline shrink-0"
              aria-label="Ver salida y error del proceso">
              CONSOLA
            </button>
            {headerJob && (
              <button type="button" onClick={() => setLogsOpen(true)}
                className={`mono text-[10.5px] truncate max-w-[420px] bg-transparent p-0 cursor-pointer hover:underline ${
                  headerFailed ? 'text-[var(--err)]' : activeJob ? 'text-[var(--acc)]' : 'text-[var(--muted)]'
                }`}
                aria-label={headerText}>
                {headerText}
              </button>
            )}
          </div>
          <div className="flex items-center gap-5">
            <span className="mono text-[10.5px] text-[var(--faint)] tracking-[0.12em]">100% LOCAL · SIN NUBE</span>
            <span className="mono text-[10.5px] tracking-[0.12em] px-2 py-0.5 border border-[var(--line)] text-[var(--muted)]"
              data-app-version title={'Versión ' + __APP_VERSION__}>v{__APP_VERSION__}</span>
            {engine.checked && (
              <span className={`mono text-[10.5px] tracking-[0.12em] px-2.5 py-1 border ${
                engine.ok
                  ? 'text-[var(--acc)] border-[var(--acc-line)]'
                  : engine.idle || engine.starting || engine.stopping
                    ? 'text-[var(--muted)] border-[var(--line)]'
                    : 'text-[var(--err)] border-[rgba(255,92,92,0.45)]'
              }`}
                title={engine.ok
                  ? 'El motor está cargado y responde.'
                  : engine.idle
                    ? 'La API está viva y el motor apagado: el primer trabajo lo despierta.'
                    : engine.stopping
                      ? 'El motor se está apagando.'
                      : engine.starting
                        ? 'El motor se está cargando.'
                        : 'La API o el motor no responden. Revisa que los servicios estén arrancados.'}>
                {engine.ok ? 'ACTIVO' : engine.idle ? 'EN REPOSO' : engine.stopping ? 'DETENIENDO' : engine.starting ? 'CONECTANDO' : 'ERROR'}
              </span>
            )}
          </div>
        </header>

        <ProcessLogs key={logsOpen ? 'open' : 'closed'} open={logsOpen} onClose={() => setLogsOpen(false)} />
        <main className="flex-1 min-h-0 overflow-hidden">
          {/* Montadas siempre: cambiar de pestaña no borra la letra ni el sondeo. */}
          <div data-panel="composer" data-active={tab === 'composer'} className={tab === 'composer' ? 'h-full overflow-y-auto' : 'hidden'}><Composer engine={engine} /></div>
          <div data-panel="uploads" data-active={tab === 'uploads'} className={tab === 'uploads' ? 'h-full overflow-y-auto' : 'hidden'}><Uploads externalRefresh={libraryTick} onChanged={() => setLibraryTick((t) => t + 1)} /></div>
          <div data-panel="mix" data-active={tab === 'mix'} className={tab === 'mix' ? 'h-full overflow-y-auto' : 'hidden'}><MixLab externalRefresh={libraryTick} /></div>
          <div data-panel="library" data-active={tab === 'library'} className={tab === 'library' ? 'h-full overflow-y-auto' : 'hidden'}><Library externalRefresh={libraryTick} /></div>
        </main>
      </div>
    </div>
  );
}

export default App;

