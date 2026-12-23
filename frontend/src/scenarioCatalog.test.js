import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { buildScenarioCatalog, scenarioLabel } from './scenarioCatalog.js';

const {requests} = JSON.parse(readFileSync(new URL('./data/mock.json',import.meta.url),'utf8'));

test('Все сценарии отправляют только тела, отдельный повтор включает оригинал', () => {
  const catalog=buildScenarioCatalog(requests);
  assert.equal(catalog.length,18);
  assert.deepEqual(catalog.map(entry=>entry.body),requests.map(entry=>entry.body));
  assert.deepEqual(catalog.at(-1).entries.map(entry=>entry.body),[requests[0].body,requests.at(-1).body]);
  assert.equal(scenarioLabel({body:requests[0].body,outcome:'CREATED'},catalog),requests[0].scenario);
  assert.equal(scenarioLabel({body:requests[0].body,outcome:'REPLAYED'},catalog),requests.at(-1).scenario);
});
