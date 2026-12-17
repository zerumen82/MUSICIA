import assert from 'node:assert/strict';
import test from 'node:test';
import { executedSummary, remixWhyLines, tempoReading, variantIdentityRows, variantPromptRows } from './remix_report.js';

test('en secuencia se listan los pasos activos con su texto efectivo', () => {
  const job = { steps: [
    { index: 0, enabled: true, prompt: 'texto del paso', effective_prompt: 'texto efectivo' },
    { index: 1, enabled: false, prompt: 'desactivado' },
    { index: 2, enabled: true, prompt: 'solo prompt' },
    { index: 3, enabled: true },
  ] };
  assert.deepEqual(variantPromptRows(job, 'sequence'), [
    { label: 'PASO 1', text: 'texto efectivo', tempo: null },
    { label: 'PASO 3', text: 'solo prompt', tempo: null },
  ]);
});

test('en el resto de ámbitos se listan las variantes con texto o tempo medido', () => {
  const job = { result: { metadata: [
    { effective_prompt: 'rock', tempo_measured: { bpm_measured: 120, bpm_confidence: 0.9 } },
    { tempo_measured: { bpm_measured: 90 } },
    {},
  ] } };
  const rows = variantPromptRows(job, 'full');
  assert.deepEqual(rows.map((row) => row.label), ['VARIANTE A', 'VARIANTE B']);
  assert.equal(rows[0].text, 'rock');
  assert.equal(rows[1].text, undefined);
});

test('cada variante enseña su semilla y la tonalidad de su base', () => {
  const job = { result: { metadata: [
    { file_name: 'v1.mp3', seed: 42, alignment: { base_key: { key: 'F major' } } },
    { file_name: 'v2.mp3', seed: 3388325216, alignment: { base_key: { key: 'E major' } } },
    { file_name: 'cover.mp3', seed: 7 },
    {},
  ] } };
  assert.deepEqual(variantIdentityRows(job), [
    { label: 'VARIANTE A', seed: 42, key: 'F major' },
    { label: 'VARIANTE B', seed: 3388325216, key: 'E major' },
    { label: 'VARIANTE C', seed: 7, key: null },
  ]);
  assert.deepEqual(variantIdentityRows(null), []);
});

test('tempoReading formatea la medida y calla cuando no hay', () => {
  assert.equal(tempoReading({ bpm_measured: 120.44, bpm_confidence: 0.9 }), ' · 120.4 BPM (confianza 90%)');
  assert.equal(tempoReading({ bpm_measured: 120 }), ' · 120.0 BPM');
  assert.equal(
    tempoReading({ bpm_measured: 84.99, bpm_confidence: 0.64, bpm_normalized: 169.98, octave: 'double' }),
    ' · 85.0 BPM (×2 = 170.0; confianza 64%)',
  );
  assert.equal(
    tempoReading({ bpm_measured: 339.98, bpm_normalized: 169.99, octave: 'half' }),
    ' · 340.0 BPM (÷2 = 170.0)',
  );
  assert.equal(tempoReading(null), '');
  assert.equal(tempoReading({ bpm_measured: 'no-numero' }), '');
});

test('executedSummary resume parámetros y resultado sin inventar', () => {
  const job = {
    effective_parameters: { model: 'acestep-v15-sft', batch_size: 2, inference_steps: 50, guidance_scale: 9 },
    result: { preserved_groups: ['vocals'], material_origin: 'stems' },
  };
  assert.deepEqual(executedSummary(job), [
    'Modelo acestep-v15-sft', 'Lote 2', '50 pasos', 'Guidance 9',
    'Conservadas: vocals', 'Material: stems',
  ]);
  assert.deepEqual(executedSummary(null), []);
  assert.deepEqual(executedSummary({}), []);
});

test('executedSummary incluye tarea y fuerza cuando existen', () => {
  const job = {
    effective_parameters: { task_type: 'cover', model: 'acestep-v15-sft', audio_cover_strength: 0.2, inference_steps: 50, guidance_scale: 9 },
    result: {},
  };
  assert.deepEqual(executedSummary(job), [
    'Tarea cover', 'Modelo acestep-v15-sft', '50 pasos', 'Guidance 9', 'Fuerza ref. 0.20',
  ]);
});


test('remixWhyLines explica cover/texto y choque de tonalidad', () => {
  const job = {
    effective_parameters: { task_type: 'cover', bpm: 150 },
    result: { metadata: [{ alignment: { base_key: { key: 'D# major' }, source_key: { key: 'G# minor' }, key_match: false, harmonically_aligned: false, transpose_semitones: -5, base_groove: { bpm: 150.9 } } }] },
  };
  const lines = remixWhyLines(job);
  assert.ok(lines.some((l) => /cover/i.test(l)));
  assert.ok(lines.some((l) => /tonalidad no coincidi/i.test(l)));
  assert.ok(lines.some((l) => /150/.test(l)));
});

test('remixWhyLines explica modo texto y no inventa sin datos', () => {
  const job = { effective_parameters: { task_type: 'text2music', bpm: 150 }, result: { metadata: [] } };
  const lines = remixWhyLines(job);
  assert.ok(lines.some((l) => /texto/i.test(l)));
  assert.equal(remixWhyLines(null).length, 0);
});
