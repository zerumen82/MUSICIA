/**
 * Etiqueta de tempo de una fila de BIBLIOTECA.
 *
 * Si la ficha trae la equivalencia de octava decidida al medir, se enseña
 * junto a la medida cruda («85 bpm (×2 = 170)»); si no, se queda el BPM
 * pedido como siempre. No calcula octavas por su cuenta: no inventa.
 */
export function libraryTempoLabel(item) {
  if (!item) return null;
  const measured = Number(item.bpm_measured);
  const normalized = Number(item.bpm_normalized);
  const octave = item.octave === 'double' ? '×2' : item.octave === 'half' ? '÷2' : null;
  if (octave && Number.isFinite(measured) && Number.isFinite(normalized)) {
    return `${Math.round(measured)} bpm (${octave} = ${Math.round(normalized)})`;
  }
  return item.bpm ? `${item.bpm} bpm` : null;
}

/**
 * Diferencia pedido/medido que BIBLIOTECA debe avisar. La octava ya aceptada
 * por el backend no es una diferencia: el aviso «PEDÍA 170 · SALIÓ 85» sería
 * falso. Sin tolerancia configurada o sin medición no se dice nada.
 */
export function libraryTempoDiff(item, tolerance) {
  if (tolerance == null || !item?.bpm || !item?.bpm_measured) return null;
  if (item.octave && item.bpm_normalized != null) return null;
  const delta = Math.abs(item.bpm - item.bpm_measured);
  return delta >= tolerance ? { asked: item.bpm, got: item.bpm_measured, delta } : null;
}
