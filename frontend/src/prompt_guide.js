/** Guía ÚNICA del prompt para toda la app. El vocabulario de estilos es solo
 *  el del modelo: las líneas literales de `genres_vocab.txt` que ofrece el
 *  GLOSARIO. Sin glosario, ningún sitio ofrece palabras de estilo propias:
 *  el detalle se escribe con tus palabras y Musicia lo traduce al inglés. */

export const PROMPT_GUIDE = [
  'El modelo (ACE-Step SFT) recibe UN texto y lo sigue literal. El vocabulario de estilos es solo el del GLOSARIO: busca y elige ahí la línea del modelo (p. ej. «hard techno») como principal o matiz; no hay otra lista de estilos en la app.',
  'Tu detalle (instrumentos, energía, estructura y restricciones) lo escribes con tus palabras, en español si quieres: Musicia lo traduce al inglés y te muestra la frase exacta que recibirá el modelo (Se envía / LEÍDO) antes de lanzar nada.',
  'El tempo, la tonalidad y la duración van en sus controles, no hace falta repetirlos en el texto.',
  'No entiende instrucciones de mezcla (volumen, pan, EQ): eso se hace con los controles de pistas y mezcla de Musicia.',
];
