import React, { useEffect, useState } from 'react';
import { isTransportBlip, PROMPT_PREVIEW_DEBOUNCE_MS, TRANSPORT_ERROR_CLEAR_MS } from '../api';
import InfoHint from './InfoHint';

const TASK_LABEL = {
  text2music: 'Generación desde texto (el prompt manda)',
  cover: 'Cover/reestilo con audio de referencia (el audio condiciona)',
  repaint: 'Repaint de tramo (conserva contexto alrededor)',
};

function sourceLabel(provenance, key) {
  const v = provenance?.[key];
  if (v === 'request') return 'tu ajuste';
  if (v === 'source_analysis') return 'medido de la fuente';
  if (v === 'source_duration') return 'duración de la fuente';
  if (v === 'configuration') return 'configuración';
  if (v === 'operation_contract') return 'contrato de la operación';
  if (v === 'not_detected') return 'no detectado';
  return v || '—';
}

function Summary({ result }) {
  const p = result.effective_parameters || {};
  const s = result.summary || {};
  const prov = result.provenance || {};
  const task = s.task_type || p.task_type;
  const strength = s.cover_strength ?? p.audio_cover_strength;
  const rows = [
    ['Tarea', TASK_LABEL[task] || task || '—'],
    ['Modelo', s.model || p.model || '—'],
    strength != null ? ['Fuerza de referencia', `${Number(strength).toFixed(2)} (${sourceLabel(prov, 'audio_cover_strength')}) — más bajo = más libertad al prompt; más alto = más fiel al audio`] : null,
    ['BPM', p.bpm != null ? `${p.bpm} (${sourceLabel(prov, 'bpm')})` : '—'],
    ['Tonalidad', p.key_scale ? `${p.key_scale} (${sourceLabel(prov, 'key_scale')})` : `— (${sourceLabel(prov, 'key_scale')})`],
    ['Duración', p.audio_duration != null ? `${p.audio_duration} s (${sourceLabel(prov, 'audio_duration')})` : '—'],
    ['Guidance', p.guidance_scale != null ? `${p.guidance_scale} (${sourceLabel(prov, 'guidance_scale')})` : '—'],
    ['Pasos', p.inference_steps != null ? `${p.inference_steps}` : '—'],
  ].filter(Boolean);
  return <div className="flex flex-col gap-1" data-effective-summary>
    {rows.map(([k, v]) => <p key={k} className="mono text-[11px]"><span className="text-[var(--faint)]">{k}:</span> {v}</p>)}
    {result.effective_prompt && <p className="mono text-[11px] whitespace-pre-wrap break-words"><span className="text-[var(--faint)]">Prompt efectivo:</span> {result.effective_prompt}</p>}
  </div>;
}

/** Consulta el mismo preparador que usa la ejecución; nunca inventa defaults. */
export default function EffectivePreview({ request, loadPreview, title = 'PARÁMETROS DEL MOTOR', why = '' }) {
  const [open, setOpen] = useState(false);
  const [answer, setAnswer] = useState(null);
  const encoded = JSON.stringify(request);
  useEffect(() => {
    if (!open) return undefined;
    let active = true;
    const timer = setTimeout(async () => {
      while (active) {
        try {
          const result = await loadPreview(JSON.parse(encoded));
          if (active) setAnswer({ key: encoded, result });
          return;
        } catch (error) {
          if (!active) return;
          if (!isTransportBlip(error.message)) { setAnswer({ key: encoded, error: error.message }); return; }
          await new Promise((resolve) => setTimeout(resolve, TRANSPORT_ERROR_CLEAR_MS));
        }
      }
    }, PROMPT_PREVIEW_DEBOUNCE_MS);
    return () => { active = false; clearTimeout(timer); };
  }, [open, encoded, loadPreview]);
  const current = answer?.key === encoded ? answer : null;
  return <details onToggle={(event) => setOpen(event.currentTarget.open)} data-effective-preview>
    <summary className="cursor-pointer flex items-center gap-2 flex-wrap"><span className="label">{title}</span>
      {why && <span onClick={(event) => event.stopPropagation()}><InfoHint label="Sobre esta vista">{why}</InfoHint></span>}
    </summary>
    {open && <div className="flex flex-col gap-2 py-2">
      {!current && <p role="status" className="mono text-[11px]">CONSULTANDO PARÁMETROS…</p>}
      {current?.error && <p role="alert" className="mono text-[11px] st-err">{current.error}</p>}
      {current?.result && <>
        <Summary result={current.result} />
        <details><summary className="label cursor-pointer">JSON TÉCNICO</summary><pre className="mono text-[11px] whitespace-pre-wrap break-words" data-engine-parameters>{JSON.stringify(current.result.effective_parameters, null, 2)}</pre></details>
        {current.result.operations && <details><summary className="label cursor-pointer">OPERACIONES DE AUDIO</summary><pre className="mono text-[11px] whitespace-pre-wrap break-words" data-audio-operations>{JSON.stringify(current.result.operations, null, 2)}</pre></details>}
        {current.result.provenance && <details><summary className="label cursor-pointer">PROCEDENCIA</summary><pre className="mono text-[11px] whitespace-pre-wrap break-words">{JSON.stringify(current.result.provenance, null, 2)}</pre></details>}
        {(current.result.warnings ?? []).map((warning, index) => <p key={index} className="mono text-[11px] text-[var(--warn)]">{typeof warning === 'string' ? warning : JSON.stringify(warning)}</p>)}
        {current.result.pending_material?.length > 0 && <p className="mono text-[11px] text-[var(--faint)]">Material derivado pendiente: {JSON.stringify(current.result.pending_material)}</p>}
      </>}
    </div>}
  </details>;
}
