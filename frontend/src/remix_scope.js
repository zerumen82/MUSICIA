/** Las dos preguntas del menú de remix: qué se conserva y qué cambia. */

export const CHANGES = {
  voice: [
    { id: 'voice', label: 'La música nueva, desde el prompt' },
  ],
  harmony: [
    { id: 'full', label: 'Todo el estilo de la canción' },
    { id: 'region', label: 'Solo un tramo' },
    { id: 'groups', label: 'Solo algunas pistas' },
    { id: 'sequence', label: 'Paso a paso, con un texto por parte' },
  ],
  none: [
    { id: 'adjust', label: 'Tempo, tonalidad, recorte o loop' },
  ],
};

export function keepOf(action) {
  if (action === 'voice') return 'voice';
  if (action === 'adjust') return 'none';
  return 'harmony';
}
