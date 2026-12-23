import {test} from 'node:test';
import assert from 'node:assert/strict';
import {displayStatus} from './resultStatus.js';
test('Ручные решения меняют только отображаемый статус, сохраняя первоначальный вердикт',()=>{
  const pending={outcome:'review'};
  assert.equal(displayStatus(pending),'review');
  for(const [type,expected] of [['Подтверждено объединение','manual_merged'],['Сделки признаны разными','distinct']]){
    const result={...pending,resolution:{type}};
    assert.equal(displayStatus(result),expected);
    assert.equal(result.outcome,'review');
    assert.equal(displayStatus(JSON.parse(JSON.stringify(result))),expected);
  }
  assert.equal(displayStatus({outcome:'merged'}),'merged');
});
