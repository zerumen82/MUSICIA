import React, { useState } from 'react';
import { api } from '../api';
import PromptTools from './PromptTools';
import EffectivePreview from './EffectivePreview';
import StyleEnglish from './StyleEnglish';
import InfoHint from './InfoHint';
import PromptGuide from './PromptGuide';
import SequencePattern from './SequencePattern';
import { patternPayload, patternSummary } from '../remix_pattern';
import useStylePrompt from '../useStylePrompt';

const field = 'px-2 py-1.5 bg-transparent border border-[var(--line)] outline-none focus:border-[var(--acc-line)] text-[12px] min-w-0';
const SECONDS_PER_MINUTE = 60;

/** Keeps the original vocal and restyles the separated instrumental as a cover beneath it. */
export default function VoiceBackingPanel({ fileName, sourceKind, duration, capabilities, busy, onRun }) {
  const [prompt, setPrompt] = useState('');
  const prepared = useStylePrompt(prompt);
  const [minutes, setMinutes] = useState('');
  const [bpm, setBpm] = useState('');
  // Decisión 2026-12-07: por defecto la base sale del texto (obedece al
  // prompt); el cover del instrumental queda como opción explícita.
  const [baseMode, setBaseMode] = useState('prompt');
  const [strength, setStrength] = useState('');
  const [seed, setSeed] = useState('42');
  const [guidance, setGuidance] = useState('');
  const [pattern, setPattern] = useState({});
  const [patternOn, setPatternOn] = useState(false);
  const [patternOpen, setPatternOpen] = useState(false);
  const [name, setName] = useState('');
  const patternForRequest = patternOn ? patternPayload(pattern) : null;
  const request = {
    file_name: fileName, source_kind: sourceKind, mode: 'voz', base_mode: baseMode, prompt: prepared.effectivePrompt,
    output_name: name.trim() || null,
    ...(minutes !== '' ? { duration_seconds: Number(minutes) * SECONDS_PER_MINUTE } : {}),
    ...(bpm !== '' ? { bpm: Number(bpm) } : {}),
    ...(strength !== '' ? { cover_strength: Number(strength) } : {}),
    ...(seed !== '' ? { seed: Number(seed) } : {}),
    ...(guidance !== '' ? { guidance_scale: Number(guidance) } : {}),
    ...(patternForRequest ? { pattern: patternForRequest } : {}),
  };
  return <div className="flex flex-col gap-3" data-voice-backing>
      <textarea aria-label="Prompt de la base con voz original" rows={3} value={prompt} disabled={busy} onChange={(event) => setPrompt(event.target.value)} placeholder="Describe el estilo del cover que acompañará la voz original" className={field} />
      <InfoHint label="Cómo se monta la voz y la base">
        <span className="block">Montaje: 1) se separa tu voz del original; 2) se crea la base y la tonalidad estimada se envía al motor solo si es fiable; 3) tu voz se cuadra con el tempo y la fase MEDIDOS de la base y se mezcla debajo.</span>
        <span className="block"><b>SOLO EL TEXTO</b> (por defecto): la base se genera desde cero con el prompt y el BPM/tono medidos. Es la opción que más obedece al estilo pedido; puede desviarse del original y se mide después.</span>
        <span className="block"><b>COVER DEL INSTRUMENTAL</b>: la base reestiliza tu instrumental separado. Conserva acordes y melodía, pero el prompt pesa menos. El cover hereda el tempo del audio: si pides otro BPM, el instrumental se estira con atempo al nuevo tempo antes del cover (la ratio queda declarada) y la voz puede quedar marcada si no cuadra.</span>
        <span className="block">La letra no se usa: la voz es tu grabación.</span>
        <span className="block">Si la base cambia de tonalidad, tu voz se transpone al tono de la base hasta 2 semitonos sin cambiar su tempo; si el ajuste es mayor, la variante se publica marcada.</span>
      </InfoHint>
      <PromptGuide />
      <PromptTools prompt={prompt} setPrompt={setPrompt} prepared={prepared} disabled={busy} />
      <label className="flex flex-col gap-1 max-w-md">
        <span className="label">BASE DE LA MÚSICA NUEVA</span>
        <select aria-label="Base de la música nueva" value={baseMode} disabled={busy} onChange={(event) => setBaseMode(event.target.value)} className="desk-select">
          <option value="prompt">Solo el texto (el prompt manda más)</option>
          <option value="cover">Cover del instrumental (conserva armonía/tempo del audio)</option>
        </select>
        <p className="mono text-[11px] text-[var(--faint)]">
          {baseMode === 'cover'
            ? 'Cover = reestiliza el instrumental separado: conserva más la base original y obedece menos al prompt. Si pides otro BPM, se estira el instrumental (puede sonar procesado).'
            : 'Solo texto = genera la base desde cero (text2music): suele obedecer mejor al prompt y al BPM pedido, pero puede alejarse más del original.'}
        </p>
      </label>
      <div className="flex gap-3 flex-wrap">
        <label className="label">MINUTOS <input aria-label="Minutos de la base con voz original" type="number" step="any" min="0" disabled={busy} value={minutes} onChange={(event) => setMinutes(event.target.value)} placeholder={duration ? (duration / SECONDS_PER_MINUTE).toFixed(2) : 'Duración original'} className={`${field} w-36`} /></label>
        <label className="label">BPM <input aria-label="BPM de la base con voz original" type="number" min={capabilities?.parameters?.bpm?.min} max={capabilities?.parameters?.bpm?.max} value={bpm} disabled={busy} onChange={(event) => setBpm(event.target.value)} placeholder="Tempo original" className={`${field} w-36`} /></label>
        {baseMode === 'cover' && <div className="flex flex-col gap-1">
          <label className="label" title="Más = más fiel a los acordes y la melodía originales; menos = más libertad de estilo. Vacío = valor de configuración.">FUERZA COVER <input aria-label="Fuerza del cover de la base con voz original" type="number" min="0" max="1" step="0.05" value={strength} disabled={busy} onChange={(event) => setStrength(event.target.value)} placeholder="auto (config)" className={`${field} w-36`} /></label>
          <div className="flex gap-1 flex-wrap">
            {[{l:'Más libre',v:'0.1'},{l:'Equilibrado',v:'0.35'},{l:'Más fiel',v:'0.6'}].map(p => <button key={p.v} type="button" disabled={busy} onClick={() => setStrength(p.v)} className={`px-2 py-0.5 text-[10px] border ${strength===p.v ? 'border-[var(--acc-line)] text-[var(--text)]' : 'border-[var(--line)] text-[var(--muted)]'}`}>{p.l}</button>)}
          </div>
          <span className="mono text-[10px] text-[var(--faint)]">Más bajo = más libertad al prompt. Más alto = más parecido al instrumental.</span>
        </div>}
        <label className="label">SEMILLA <input aria-label="Semilla de la base con voz original" type="number" min={capabilities?.parameters?.seed?.min} max={capabilities?.parameters?.seed?.max} step="1" value={seed} disabled={busy} onChange={(event) => setSeed(event.target.value)} placeholder="Aleatoria" className={`${field} w-36`} /></label>
        <label className="label flex flex-col gap-1" title="Más = más obediencia al prompt">GUIDANCE
          <input aria-label="Guidance de la base con voz original" type="range" min={0} max={30} step={0.5} value={guidance === '' ? 7 : Number(guidance)} disabled={busy} onChange={(event) => setGuidance(event.target.value)} className="w-48" />
          <span className="mono text-[11px] text-[var(--muted)]">{guidance === '' ? 'auto' : Number(guidance).toFixed(1)}</span>
          <span className="mono text-[11px] text-[var(--faint)]">más = más obediencia al prompt</span>
        </label>
      </div>
      <div className="flex flex-col gap-2 border border-[var(--line)] rounded p-2" data-voice-pattern>
        <button type="button" disabled={busy} aria-expanded={patternOpen} onClick={() => setPatternOpen(!patternOpen)}
          className={`btn btn-ghost min-h-8 px-2 self-start ${patternOn ? '!border-[var(--acc-line)] !text-[var(--acc)]' : ''}`}>
          {patternOn ? `PATRÓN ACTIVO · ${patternSummary(pattern)}` : 'PATRÓN DE BATERÍA (OCULTO)'}
        </button>
        {!patternOn && <span className="mono text-[11px] text-[var(--faint)]">Oculto y desactivado: no se envía nada hasta abrirlo, marcar golpes y activarlo.</span>}
        {patternOpen && <>
          <label className="flex items-center gap-2 text-[13px]">
            <input type="checkbox" aria-label="Usar patrón en la base" checked={patternOn} disabled={busy}
              onChange={(event) => setPatternOn(event.target.checked)} />
            Usar patrón en la base (fuerza el ritmo de batería)
          </label>
          <SequencePattern key="voice" pattern={pattern} capabilities={capabilities}
            disabled={busy || !patternOn} onChange={setPattern} />
          {patternOn && <button type="button" disabled={busy} onClick={() => setPatternOn(false)} className="btn btn-ghost min-h-8 px-2 self-start">DESACTIVAR PATRÓN</button>}
        </>}
      </div>
      <label className="label">NOMBRE <input aria-label="Nombre de la base con voz original" value={name} disabled={busy} onChange={(event) => setName(event.target.value)} placeholder="Nombre de las variantes" className={`${field} w-full mt-1`} /></label>
      {prepared.ready && <StyleEnglish text={prepared.effectivePrompt} />}
      {prepared.ready && <EffectivePreview request={request} loadPreview={api.remixAiPreview} why="Lo que se enviará al pulsar CONSERVAR VOZ Y CREAR BASE." />}
      <button type="button" onClick={() => { if (prepared.ready && prepared.effectivePrompt) void onRun(request); }} disabled={busy || !capabilities || !prepared.ready || !prepared.effectivePrompt} className="btn btn-signal btn-md px-4 self-start">CONSERVAR VOZ Y CREAR BASE</button>
  </div>;
}
