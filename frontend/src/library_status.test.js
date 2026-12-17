import assert from 'node:assert/strict';
import test from 'node:test';
import { coherenceNote, filterLibraryItems, latestPerVersion, versionKey } from './library_status.js';

test('las versiones de la misma canción comparten clave', () => {
  assert.equal(versionKey('sinbpoom-con-voz.mp3'), 'sinbpoom-con-voz');
  assert.equal(versionKey('sinbpoom-con-voz (4).mp3'), 'sinbpoom-con-voz');
  assert.equal(versionKey('tema-v2.mp3'), 'tema');
  assert.equal(versionKey('tema (10).mp3'), 'tema');
});

test('la biblioteca enseña la última versión y esconde las anteriores', () => {
  const items = [
    { name: 'tema.mp3', modified: '2026-12-06T10:00:00+00:00' },
    { name: 'tema (3).mp3', modified: '2026-12-07T10:00:00+00:00' },
    { name: 'otra.mp3', modified: '2026-12-05T10:00:00+00:00' },
  ];
  const { shown, hidden } = latestPerVersion(items);
  assert.deepEqual(shown.map((i) => i.name).sort(), ['otra.mp3', 'tema (3).mp3']);
  assert.deepEqual(hidden.map((i) => i.name), ['tema.mp3']);
});

test('sin ficha de coherencia no se inventa una marca', () => {
  assert.equal(coherenceNote({}), '');
  assert.equal(coherenceNote(null), '');
});

test('tonalidad distinta sin transponer se marca con ambas', () => {
  assert.equal(
    coherenceNote({
      coherence: { key_match: false, tempo_match: true, transpose_semitones: 0, base_key: 'E major', source_key: 'A# minor' },
    }),
    'TONO base en E major ≠ fuente en A# minor',
  );
});

test('tonalidad corregida indica cuántos semitonos se movió la voz', () => {
  assert.equal(
    coherenceNote({
      coherence: { key_match: false, tempo_match: true, transpose_semitones: -2, base_key: 'G# minor', source_key: 'A# minor' },
    }),
    'TONO base en G# minor · VOZ MOVIDA -2 ST',
  );
});

test('tempo distinto se añade a la marca', () => {
  assert.equal(
    coherenceNote({
      coherence: { key_match: true, tempo_match: false, transpose_semitones: 0 },
    }),
    'TEMPO DE LA BASE ≠ FUENTE',
  );
});

test('coincidencia total o desconocida no produce aviso', () => {
  assert.equal(coherenceNote({ coherence: { key_match: true, tempo_match: true } }), '');
  assert.equal(coherenceNote({ coherence: { key_match: null, tempo_match: null } }), '');
});


test('filterLibraryItems filtra por texto y tipo', () => {
  const items = [
    { name: 'rock-final.mp3', prompt: 'guitarra', task_type: 'remix' },
    { name: 'rock-base.mp3', prompt: 'guitarra', task_type: 'instrumental' },
    { name: 'voz.mp3', prompt: 'balada', task_type: 'vocals' },
  ];
  assert.deepEqual(filterLibraryItems(items, { q: 'rock', kind: 'all' }).map((i) => i.name), ['rock-final.mp3', 'rock-base.mp3']);
  assert.deepEqual(filterLibraryItems(items, { q: '', kind: 'final' }).map((i) => i.name), ['rock-final.mp3']);
  assert.deepEqual(filterLibraryItems(items, { q: '', kind: 'part' }).map((i) => i.name), ['rock-base.mp3', 'voz.mp3']);
  assert.deepEqual(filterLibraryItems(items, { q: 'balada', kind: 'all' }).map((i) => i.name), ['voz.mp3']);
});
