import assert from 'node:assert/strict';
import test from 'node:test';
import { libraryTempoDiff, libraryTempoLabel } from './library_tempo.js';

test('libraryTempoLabel enseña la octava sin ocultar la medida', () => {
  assert.equal(
    libraryTempoLabel({ bpm: 170, bpm_measured: 84.99, bpm_normalized: 169.98, octave: 'double' }),
    '85 bpm (×2 = 170)',
  );
  assert.equal(
    libraryTempoLabel({ bpm: 170, bpm_measured: 340, bpm_normalized: 170, octave: 'half' }),
    '340 bpm (÷2 = 170)',
  );
  assert.equal(libraryTempoLabel({ bpm: 180 }), '180 bpm');
  assert.equal(libraryTempoLabel({}), null);
});

test('libraryTempoDiff calla con la octava aceptada y avisa sin ella', () => {
  assert.equal(
    libraryTempoDiff({ bpm: 170, bpm_measured: 85, bpm_normalized: 170, octave: 'double' }, 3),
    null,
  );
  assert.deepEqual(
    libraryTempoDiff({ bpm: 180, bpm_measured: 170 }, 3),
    { asked: 180, got: 170, delta: 10 },
  );
  assert.equal(libraryTempoDiff({ bpm: 180, bpm_measured: 170 }, null), null);
});
