/**
 * Resúmenes legibles de un trabajo de remix.
 *
 * Vive fuera de los componentes para poder probarlo: qué texto recibió el
 * motor en cada variante, qué tempo se midió y qué parámetros se ejecutaron.
 */

/** Texto del paso de secuencia o de la variante, con su tempo medido si lo hay. */
export function variantPromptRows(job, scope) {
  const steps = job?.result?.steps ?? job?.steps ?? [];
  if (scope === 'sequence') {
    return steps
      .filter((step) => step.enabled && (step.effective_prompt || step.prompt))
      .map((step) => ({
        label: `PASO ${step.index + 1}`,
        text: step.effective_prompt || step.prompt,
        tempo: step.tempo_measured ?? null,
      }));
  }
  return (job?.result?.metadata ?? [])
    .map((item, index) => ((item.effective_prompt || item.tempo_measured?.bpm_measured)
      ? {
        label: `VARIANTE ${String.fromCharCode(65 + index)}`,
        text: item.effective_prompt,
        tempo: item.tempo_measured ?? null,
      }
      : null))
    .filter(Boolean);
}

/** Semilla y tonalidad reales de cada variante, tal como quedaron en la ficha.
 *
 * En el modo voz la tonalidad útil es la de la base generada
 * (`alignment.base_key`); en otros remixes solo hay semilla. Lo que falta no
 * se inventa: la fila se omite si no hay ningún dato.
 */
export function variantIdentityRows(job) {
  return (job?.result?.metadata ?? [])
    .map((item, index) => {
      const seed = item?.seed ?? null;
      const key = item?.alignment?.base_key?.key ?? null;
      if (seed == null && !key) return null;
      return { label: `VARIANTE ${String.fromCharCode(65 + index)}`, seed, key };
    })
    .filter(Boolean);
}

/** « · 84,9 BPM (×2 = 169,9; confianza 64 %)» o vacío si no hay medida. */
export function tempoReading(tempo) {
  if (!tempo || !Number.isFinite(Number(tempo.bpm_measured))) return '';
  const measured = Number(tempo.bpm_measured);
  const normalized = Number(tempo.bpm_normalized);
  const octave = tempo.octave === 'double' ? '×2' : tempo.octave === 'half' ? '÷2' : null;
  const confidence = Number(tempo.bpm_confidence);
  const parts = [];
  if (octave && Number.isFinite(normalized)) parts.push(`${octave} = ${normalized.toFixed(1)}`);
  if (Number.isFinite(confidence)) parts.push(`confianza ${(confidence * 100).toFixed(0)}%`);
  return ` · ${measured.toFixed(1)} BPM${parts.length ? ` (${parts.join('; ')})` : ''}`;
}

/** Resumen legible de lo ejecutado; el JSON completo queda para el detalle. */
export function executedSummary(job) {
  if (!job) return [];
  const params = job.effective_parameters ?? {};
  const rows = [];
  if (params.task_type) rows.push(`Tarea ${params.task_type}`);
  if (params.model) rows.push(`Modelo ${params.model}`);
  if (params.batch_size) rows.push(`Lote ${params.batch_size}`);
  if (params.inference_steps) rows.push(`${params.inference_steps} pasos`);
  if (Number.isFinite(Number(params.guidance_scale))) rows.push(`Guidance ${params.guidance_scale}`);
  const strength = params.audio_cover_strength ?? params.cover_strength;
  if (strength != null && Number.isFinite(Number(strength))) rows.push(`Fuerza ref. ${Number(strength).toFixed(2)}`);
  if (params.repaint_mode) rows.push(`Repaint ${params.repaint_mode}`);
  if (job.result?.preserved_groups?.length) rows.push(`Conservadas: ${job.result.preserved_groups.join(', ')}`);
  if (job.result?.material_origin) rows.push(`Material: ${job.result.material_origin}`);
  return rows;
}

/** Líneas cortas y honestas para explicar por qué pudo sonar así. */
export function remixWhyLines(job) {
  if (!job) return [];
  const params = job.effective_parameters ?? job.result?.effective_parameters ?? {};
  const meta = (job.result?.metadata ?? [])[0] ?? {};
  const align = meta.alignment ?? job.result?.alignment ?? {};
  const task = String(params.task_type || meta.task_type || job.task_type || '').toLowerCase();
  const baseMode = String(job.result?.base_mode || meta.base_mode || '').toLowerCase();
  const lines = [];

  if (task === 'cover' || baseMode === 'cover') {
    lines.push('Base por cover: conserva más la armonía/estructura de la fuente; obedece menos al texto. La intro de la fuente puede heredarse.');
  } else if (task === 'text2music' || baseMode === 'prompt' || baseMode === 'text2music') {
    lines.push('Base por texto: obedece más al prompt, pero el modelo puede no respetar la tonalidad pedida.');
  } else if (task === 'repaint') {
    lines.push('Tramo por repaint: rehace solo la zona marcada; la estructura global se conserva.');
  }

  const baseKey = align?.base_key?.key || align?.base_key || job?.base_key?.key || null;
  const sourceKey = align?.source_key?.key || align?.source_key || job?.source_key?.key || null;
  if (align.key_match === false) {
    const b = typeof baseKey === 'string' ? baseKey : null;
    const s = typeof sourceKey === 'string' ? sourceKey : null;
    const moved = Number(align.transpose_semitones);
    const move = Number.isFinite(moved) && moved !== 0 ? ` (ajuste ${moved > 0 ? '+' : ''}${moved} st no aplicado)` : '';
    lines.push(`Tonalidad no coincidió${b || s ? `: base ${b || '?'} / fuente ${s || '?'}` : ''}${move}. Puede sonar “chocando”.`);
  } else if ((align.key_match == null) && (baseKey || sourceKey)) {
    lines.push('Tonalidad no fiable (medición insegura): no se forzó ajuste automático.');
  }

  const askedBpm = Number(params.bpm || job?.bpm || meta?.bpm_requested);
  const measured = align?.base_groove?.bpm ?? meta?.tempo_measured?.bpm_normalized ?? meta?.tempo_measured?.bpm_measured ?? meta?.bpm_measured;
  const m = Number(measured);
  if (Number.isFinite(askedBpm) && askedBpm > 0 && Number.isFinite(m) && m > 0) {
    const diff = Math.abs(askedBpm - m);
    if (diff >= 2) lines.push(`BPM pedido ${Math.round(askedBpm)} · medido ~${Math.round(m)}.`);
    else lines.push(`BPM pedido ${Math.round(askedBpm)} · medido ~${Math.round(m)} (encaja).`);
  } else if (Number.isFinite(askedBpm) && askedBpm > 0) {
    lines.push(`BPM pedido ${Math.round(askedBpm)}.`);
  }

  const durAsked = Number(params.audio_duration || params.duration_seconds);
  const durOut = Number(meta?.duration_seconds || job?.duration_seconds);
  if (Number.isFinite(durAsked) && Number.isFinite(durOut) && Math.abs(durAsked - durOut) > 3) {
    lines.push(`Duración pedida ${Math.round(durAsked)} s · salida ${Math.round(durOut)} s (el modelo/modo puede limitarla).`);
  }
  return lines;
}
