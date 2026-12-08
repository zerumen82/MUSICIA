import test from 'node:test';
import assert from 'node:assert/strict';
import { CHANGES, keepOf } from './remix_scope.js';

test('cada acción cae en una sola pregunta de conservación', () => {
  assert.equal(keepOf('voice'), 'voice');
  assert.equal(keepOf('adjust'), 'none');
  for (const id of ['full', 'region', 'groups', 'sequence']) {
    assert.equal(keepOf(id), 'harmony');
  }
});

test('cada acción aparece una vez en el segundo desplegable de su grupo', () => {
  for (const id of ['full', 'region', 'groups', 'sequence', 'voice', 'adjust']) {
    const options = CHANGES[keepOf(id)].map((item) => item.id);
    assert.equal(options.filter((item) => item === id).length, 1, id);
  }
});
