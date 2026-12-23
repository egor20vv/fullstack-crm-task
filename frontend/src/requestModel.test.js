import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {validateRequest,parseDraft,normalizeForm} from './requestModel.js';
const load=name=>JSON.parse(readFileSync(new URL(`../../docs/raw_task/${name}`,import.meta.url),'utf8'));
const mock=load('mock.json');
const validate=body=>validateRequest(body,load('deal.schema.json'),load('contact.schema.json'));
test('Все исходные запросы проходят проверку исходных JSON Schema',()=>{
  for(const entry of mock.requests)assert.deepEqual(validate(entry.body),[],entry.scenario);
});
test('JSON обновляет модель только после синтаксической и структурной проверки',()=>{
  assert(parseDraft('{',validate).errors.length>0);
  assert(parseDraft('null',validate).errors.length>0);
  assert(parseDraft('{"request_id":"x"}',validate).errors.length>0);
  const body=structuredClone(mock.requests[0].body);
  body.opportunity=0;body.closed=false;body.comments='';body.custom_fields.extra={unknown:true};
  const result=parseDraft(JSON.stringify(body),validate);
  assert.deepEqual(result.errors,[]);assert.deepEqual(result.value,body);
});
test('Типы контактов и единственный основной контакт проверяются',()=>{
  const body=structuredClone(mock.requests[0].body);
  body.contacts[0].contact.phones[0].value_type=42;
  assert(validate(body).length>0);
  body.contacts[0].contact={phones:[]};assert.deepEqual(validate(body),[]);
  body.contacts[0].is_primary=false;assert(validate(body).some(x=>x.includes('основной')));
});
test('Контракт сервера допускает отсутствующие timestamps, но не смешанные ссылки',()=>{
  const body=structuredClone(mock.requests[0].body);
  delete body.created_at;
  assert.deepEqual(validate(body),[]);
  body.contacts[0].contact={id:101,first_name:'Anna'};
  assert(validate(body).some(error=>error.includes('только id')));
});
test('Справочники, календарь и денежная точность согласованы с API',()=>{
  const body=structuredClone(mock.requests[0].body);
  body.currency_id='CAD';assert(validate(body).length>0);
  body.currency_id='USD';body.created_at='2026-02-30T12:00:00Z';assert(validate(body).length>0);
  body.created_at='2026-02-28T12:00:00Z';body.opportunity=0.123;assert(validate(body).length>0);
  body.opportunity=0.29;body.stage_id='FOLLOW_UP';
  assert(validate(body).length>0);
  assert.deepEqual(validateRequest(body,load('deal.schema.json'),load('contact.schema.json'),{stages:['FOLLOW_UP'],currencies:['USD']}),[]);
});
test('Форма преобразует списки ID без потери null, false и неизвестных полей',()=>{
  const draft={request_id:'x',custom_fields:{birth_certificates:'503, 504',grade:null,extra:false},opportunity:0};
  const result=normalizeForm(draft);
  assert.deepEqual(result.custom_fields.birth_certificates,[503,504]);
  assert.equal(result.custom_fields.grade,null);assert.equal(result.custom_fields.extra,false);assert.equal(result.opportunity,0);
  assert.equal(draft.custom_fields.birth_certificates,'503, 504');
});
