import React from 'react';
import InfoHint from './InfoHint';
import { CHANGES, keepOf } from '../remix_scope';

const KEEPS = [
  { id: 'voice', label: 'Tu voz' },
  { id: 'harmony', label: 'La armonía y la estructura' },
  { id: 'none', label: 'Nada: solo ajustes de tempo, tono o corte' },
];

export default function RemixScopeSelector({
  fileName, duration, action, setAction, setSolo, capabilities, busy, grooveBusy, error, scopeWhy,
}) {
  const keep = keepOf(action);
  const options = CHANGES[keep];
  const change = options.some((item) => item.id === action) ? action : options[0].id;
  const disabled = busy || grooveBusy || !capabilities;
  const chooseKeep = (next) => {
    setAction(CHANGES[next][0].id);
    if (setSolo) setSolo(null);
  };

  return (
    <>
      <div className="flex flex-col gap-2">
        <p className="text-[13px] text-[var(--muted)]">{fileName}{duration == null ? '' : ` · ${Number(duration).toFixed(1)} s`}</p>
        <div className="grid gap-2 sm:grid-cols-2">
          <label className="flex flex-col gap-1">
            <span className="text-[13px] text-[var(--text)] flex items-center gap-2">1 · Qué conservo
              <InfoHint label="Qué se conserva">
                Tu voz mantiene la pista cantada y genera música nueva debajo. La armonía conserva la base y cambia el estilo, un tramo o algunas pistas. Nada deja la canción como está y solo aplica tempo, tonalidad, recorte o loop.
              </InfoHint>
            </span>
            <select aria-label="Qué conservo" className="desk-select" disabled={disabled}
              value={keep} onChange={(event) => chooseKeep(event.target.value)}>
              {KEEPS.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-[13px] text-[var(--text)] flex items-center gap-2">2 · Qué cambio
              <InfoHint label="Qué cambia">
                Todo el estilo rehace el tema entero desde el texto. Un tramo solo reescribe la parte marcada. Por pistas decide qué se conserva, transforma o quita en cada grupo. Paso a paso reparte la canción y cada paso es una llamada al motor con su propio texto.
              </InfoHint>
            </span>
            <select aria-label="Qué cambio" className="desk-select" disabled={disabled}
              value={change} onChange={(event) => { setAction(event.target.value); if (setSolo) setSolo(null); }}>
              {options.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
            </select>
          </label>
        </div>
        {!capabilities && !error && <span className="text-[13px] text-[var(--muted)]">Cargando opciones…</span>}
      </div>
      {scopeWhy && <p className="text-[13px] leading-snug">{scopeWhy}</p>}
    </>
  );
}
