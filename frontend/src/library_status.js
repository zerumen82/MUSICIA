// Marca persistente de las variantes del modo voz (ficha `coherence`).
// No decide nada ni descarta: solo hace legible lo que midió el backend.
// Agrupa los intentos de la misma canción: `tema`, `tema (2)` y
// `tema-con-voz (3)` son versiones del mismo trabajo, no canciones distintas.
// La biblioteca enseña la última y deja las anteriores detrás de un botón;
// no borra ni oculta nada de forma irreversible.
export function versionKey(name) {
  return String(name ?? '')
    .replace(/\.mp3$/i, '')
    .replace(/\s*\(\d+\)$/, '')
    .replace(/-v\d+$/i, '')
    .trim();
}

export function latestPerVersion(items) {
  const groups = new Map();
  for (const item of items ?? []) {
    const key = versionKey(item?.name);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  const shown = [];
  const hidden = [];
  for (const list of groups.values()) {
    const ordered = [...list].sort(
      (a, b) => new Date(b?.modified ?? 0) - new Date(a?.modified ?? 0),
    );
    shown.push(ordered[0]);
    hidden.push(...ordered.slice(1));
  }
  return { shown, hidden };
}

export function coherenceNote(item) {
  const c = item?.coherence;
  if (!c) return '';
  const notes = [];
  if (c.key_match === false) {
    const base = c.base_key ? `base en ${c.base_key}` : 'base en otra tonalidad';
    const source = c.source_key ? `fuente en ${c.source_key}` : 'fuente';
    const moved = Number(c.transpose_semitones);
    notes.push(
      Number.isFinite(moved) && moved !== 0
        ? `TONO ${base} · VOZ MOVIDA ${moved > 0 ? '+' : ''}${moved} ST`
        : `TONO ${base} ≠ ${source}`,
    );
  }
  if (c.tempo_match === false) notes.push('TEMPO DE LA BASE ≠ FUENTE');
  return notes.join(' · ');
}

export function isPart(item) {
  return item?.task_type === 'vocals' || item?.task_type === 'instrumental'
    || /-(base|voces)(-v\d+)?\.mp3$/i.test(item?.name ?? '');
}

export function filterLibraryItems(items, { q = '', kind = 'all' } = {}) {
  const needle = String(q || '').trim().toLowerCase();
  return (items ?? []).filter((item) => {
    const part = isPart(item);
    if (kind === 'final' && part) return false;
    if (kind === 'part' && !part) return false;
    if (!needle) return true;
    const hay = `${item?.name ?? ''} ${item?.prompt ?? ''} ${item?.task_type ?? ''}`.toLowerCase();
    return hay.includes(needle);
  });
}

