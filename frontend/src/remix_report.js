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
