import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createState, processRequest } from './demo.js';
const mock = JSON.parse(readFileSync(new URL('../../raw_task/mock.json', import.meta.url), 'utf8'));
test('Повторная доставка не создаёт новую сделку', () => {
  const state = createState(mock.initial_state);
  assert.equal(processRequest(mock.requests[0], state).outcome, 'created');
  const count = state.deals.length;
  assert.equal(processRequest(mock.requests.at(-1), state).outcome, 'repeated');
  assert.equal(state.deals.length, count);
});
test('Разные дети одной семьи не объединяются', () => {
  assert.equal(processRequest(mock.requests[1], createState(mock.initial_state)).outcome, 'created');
});
test('Конфликт req-16 сохраняет обе сделки и исходные документы', () => {
  const state = createState(mock.initial_state);
  const result = processRequest(mock.requests[15], state);
  assert.equal(result.outcome, 'review');
  assert.deepEqual(result.conflicts, ['grade', 'opportunity']);
  assert.equal(state.deals.find(d => d.id === 1001).custom_fields.signed_agreement, 501);
  assert.equal(state.deals.find(d => d.id === result.incomingId).custom_fields.signed_agreement, 502);
});
test('Прогон всех сценариев не меняет исходный набор', () => {
  const original = JSON.stringify(mock);
  const state = createState(mock.initial_state);
  const results = mock.requests.map(r => processRequest(r, state));
  assert.equal(results.length, 18);
  assert.equal(results.filter(r => r.outcome === 'error').length, 0);
  assert.equal(JSON.stringify(mock), original);
  assert.equal(results.at(-1).outcome, 'repeated');
});
