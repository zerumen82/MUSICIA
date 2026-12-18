import React, { useEffect, useState, useRef } from 'react';
import { Clipboard, X, Download, Search } from 'lucide-react';
import { api, actionError, JOB_POLL_INTERVAL_MS } from '../api';
import { currentProcessLogStreams } from '../process_log_view';

const STREAM_CONFIG = {
  engine_stdout: { label: 'MOTOR', color: 'var(--acc)', bg: 'rgba(184,255,41,0.08)', icon: '▶' },
  engine_stderr: { label: 'ERR-MOTOR', color: 'var(--err)', bg: 'rgba(255,92,92,0.08)', icon: '✗' },
  api_stderr: { label: 'ERR-API', color: 'var(--warn)', bg: 'rgba(255,184,41,0.08)', icon: '⚠' },
};

const STREAM_ORDER = ['engine_stdout', 'engine_stderr', 'api_stderr'];

function mergeStreams(streams) {
  const merged = [];
  for (const id of STREAM_ORDER) {
    const stream = streams.find(s => s.id === id);
    if (!stream || !stream.present || !stream.text) continue;
    const config = STREAM_CONFIG[id];
    stream.text.split('\n').forEach((line, idx) => {
      if (line.trim() === '') return;
      merged.push({
        key: `${id}-${idx}`,
        streamId: id,
        streamLabel: config.label,
        streamColor: config.color,
        streamBg: config.bg,
        icon: config.icon,
        line,
        lineNumber: idx + 1,
      });
    });
  }
  return merged;
}

function filterLines(lines, query) {
  if (!query) return lines;
  const q = query.toLowerCase();
  return lines.filter(item => item.line.toLowerCase().includes(q));
}

export default function ProcessLogs({ open, onClose }) {
  const [streams, setStreams] = useState([]);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [autoScroll, setAutoScroll] = useState(true);
  const [showLineNumbers, setShowLineNumbers] = useState(false);
  const logRef = useRef(null);
  const lastStreamHash = useRef('');

  useEffect(() => {
    if (!open) return;
    let mounted = true;
    const run = async () => {
      try {
        const data = await api.processLogs();
        if (mounted) {
          setStreams(currentProcessLogStreams(data.streams ?? []));
          setError('');
        }
      } catch (failure) {
        if (mounted) setError(actionError(failure.message) ?? '');
        // Error capturado intencionadamente: se muestra en el banner superior
      }
    };
    void run();
    const timer = setInterval(run, JOB_POLL_INTERVAL_MS);
    return () => { mounted = false; clearInterval(timer); };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event) => {
      if (event.key === 'Escape') onClose();
      if (event.key === 'f' && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        document.querySelector('[data-log-search]')?.focus();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  const merged = mergeStreams(streams);
  const filtered = filterLines(merged, search);
  const currentHash = JSON.stringify(streams.map(s => `${s.id}:${s.text?.length ?? 0}`));

  useEffect(() => {
    if (!autoScroll || !logRef.current) return;
    if (currentHash !== lastStreamHash.current) {
      lastStreamHash.current = currentHash;
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [merged, autoScroll, currentHash]);

  const handleScroll = (e) => {
    const { scrollTop, scrollHeight, clientHeight } = e.target;
    const atBottom = scrollHeight - scrollTop - clientHeight < 50;
    setAutoScroll(atBottom);
  };

  const copyAll = async () => {
    const text = filtered.map(f => `[${f.streamLabel}] ${f.line}`).join('\n');
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      // Portapapeles bloqueado sin interacción de usuario; se ignora
    }
  };

  const downloadAll = () => {
    const text = filtered.map(f => `[${f.streamLabel}] ${f.line}`).join('\n');
    const blob = new Blob([text], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `musicia-logs-${Date.now()}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const clearSearch = () => setSearch('');

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4" role="presentation" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label="Consola unificada del proceso" data-process-logs
        className="w-full max-w-5xl max-h-[90vh] h-[90vh] bg-[var(--surface)] border border-[var(--line)] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}>
        
        {/* Header */}
        <div className="flex items-center justify-between gap-3 p-3 border-b border-[var(--line)] shrink-0">
          <div className="flex items-center gap-3">
            <h3 className="text-[13px] font-medium text-[var(--text)]">Consola unificada</h3>
            <span className="text-[11px] text-[var(--faint)] mono">
              {streams.filter(s => s.present).length}/{STREAM_ORDER.length} streams activos
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={copyAll} className="btn btn-ghost btn-sm px-3" title="Copiar todo (filtrado)">
              <Clipboard className="w-4 h-4" /> COPIAR
            </button>
            <button onClick={downloadAll} className="btn btn-ghost btn-sm px-3" title="Descargar como .txt">
              <Download className="w-4 h-4" /> GUARDAR
            </button>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={showLineNumbers} onChange={(e) => setShowLineNumbers(e.target.checked)}
                className="w-3 h-3 accent-[var(--acc)]" />
              <span className="text-[11px] text-[var(--muted)]">Nº línea</span>
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={autoScroll} onChange={(e) => setAutoScroll(e.target.checked)}
                className="w-3 h-3 accent-[var(--acc)]" />
              <span className="text-[11px] text-[var(--muted)]">Auto-scroll</span>
            </label>
            <button onClick={onClose} className="btn btn-ghost btn-sm p-2" aria-label="Cerrar">
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Search bar */}
        <div className="p-3 border-b border-[var(--line)] shrink-0">
          <div className="relative max-w-xl">
            <Search className="absolute left-2 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--faint)]" />
            <input
              type="text"
              data-log-search
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onClick={(e) => e.stopPropagation()}
              placeholder="Filtrar logs... (Ctrl+F)"
              className="w-full pl-8 pr-8 py-1.5 text-[11px] bg-[var(--bg)] border border-[var(--line)] rounded-[4px] text-[var(--text)] placeholder-[var(--faint)] focus:outline-none focus:border-[var(--acc)]"
            />
            {search && (
              <button onClick={clearSearch} className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--faint)] hover:text-[var(--text)]">
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
          {search && (
            <span className="ml-3 text-[11px] text-[var(--muted)] mono">
              {filtered.length} de {merged.length} líneas
            </span>
          )}
        </div>

        {/* Error banner */}
        {error && (
          <div className="p-3 border-b border-[var(--line)] bg-[rgba(255,92,92,0.1)] shrink-0">
            <p role="alert" className="mono text-[11px] text-[var(--err)]">{error}</p>
          </div>
        )}

        {/* Log content */}
        <div ref={logRef} onScroll={handleScroll} className="flex-1 overflow-y-auto p-3" data-log-content>
          {filtered.length === 0 ? (
            <div className="h-full flex items-center justify-center text-[var(--faint)]">
              {search ? 'Sin coincidencias' : 'No hay logs disponibles todavía'}
            </div>
          ) : (
            <pre className="mono text-[11px] whitespace-pre-wrap break-words text-[var(--text)] select-none">
              {filtered.map((item, idx) => (
                <div key={item.key} className={`py-0.5 px-2 ${idx % 2 === 0 ? 'bg-[var(--bg)]' : ''}`} style={{ backgroundColor: item.streamBg }}>
                  {showLineNumbers && (
                    <span className="inline-block w-10 text-right text-[var(--faint)] mr-2 select-none" style={{ userSelect: 'none' }}>
                      {item.lineNumber.toString().padStart(4, ' ')}
                    </span>
                  )}
                  <span className="inline-block w-20 shrink-0 text-right mr-2 select-none" style={{ color: item.streamColor, userSelect: 'none' }}>
                    {item.streamLabel}
                  </span>
                  <span className="text-[var(--faint)] mr-2 select-none">{item.icon}</span>
                  <span>{item.line}</span>
                  <span className="block" />
                </div>
              ))}
            </pre>
          )}
          {/* Bottom anchor for auto-scroll */}
          <div ref={(el) => { if (autoScroll && el) el.scrollIntoView(); }} />
        </div>

        {/* Footer hint */}
        <div className="p-2 border-t border-[var(--line)] shrink-0 text-center">
          <span className="text-[10px] text-[var(--faint)] mono">
            Click fuera o ESC para cerrar · Ctrl+F buscar · Auto-scroll se desactiva al hacer scroll manual
          </span>
        </div>
      </div>
    </div>
  );
}