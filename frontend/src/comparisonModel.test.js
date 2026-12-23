import {test} from 'node:test';
import assert from 'node:assert/strict';
import {comparisonRows,displayComparisonValue,sameDisplayValue} from './comparisonModel.js';

test('Сравнение сохраняет отличия контактов, документов и пустых значений',()=>{
  const first={id:1001,custom_fields:{grade:'G5',flag:false},opportunity:1500,currency_id:'USD',contacts:[{contact_id:101,is_primary:true,sort:0}],files:[{role:'signed_agreement',file_id:501,is_current:true}]};
  const second={id:1031,custom_fields:{grade:'G6',flag:0},opportunity:2000,currency_id:'USD',contacts:[{contact_id:101,is_primary:false,sort:1}],files:[{role:'signed_agreement',file_id:502,is_current:true}]};
  const rows=comparisonRows([first,second],{files:{501:{name:'contract.pdf'},502:{name:'contract.pdf'}},contacts:{101:{first_name:'Anna'}}},{financial:[{},{}],'custom_fields.grade':['G5','G6',null]});
  const row=key=>rows.find(item=>item.key===key);
  assert(row('custom_fields.grade').conflict);
  assert(row('custom_fields.flag').different);
  assert(row('contact:101').different);
  assert(row('file:signed_agreement:501').different);
  assert(row('file:signed_agreement:502').different);
  assert.equal(displayComparisonValue(row('contact:101').values[0],'contact'),'Основной · порядок 0');
  assert.equal(displayComparisonValue(row('file:signed_agreement:501').values[1],'file'),'Нет связи');
  assert(!sameDisplayValue(null,undefined));
  assert(!sameDisplayValue(false,0));
});
