import { test } from 'node:test';
import assert from 'node:assert/strict';
import { candidateLabel, dealList, defaultParticipants, evidencePresentation, identitySource, makeChoices, parseItem, parseRun, studentLabel, withReview } from './serverModel.js';
import { displayStatus } from './resultStatus.js';

const deal = id => ({ uid:{run_id:'r',value:id}, custom_fields:{student_name:'John Smith'}, contacts:[{contact_id:101,is_primary:true}], files:[{file_id:501,role:'signed_agreement',is_current:true}], version:1 });

test('Имя из комментария и причины исключения отображаются из серверного результата',()=>{
  const source={...deal(1), custom_fields:{},student_identity:{value:'Maya Wood',source:'comments',conflict:false}};
  assert.equal(studentLabel(source),'Maya Wood');
  assert.equal(identitySource(source),'Комментарий');
  assert.equal(evidencePresentation('student_name:DIFFERENT').tone,'different');
  assert.equal(evidencePresentation('student_name:REVIEW').tone,'warning');
  assert.equal(candidateLabel({candidateRoles:{1:'INDEPENDENT_PIPELINE'}},1),'Независимая воронка');
});

test('Результат сервера сохраняет исходный статус, группу и нормализованные ссылки',()=>{
  const item=parseItem({run_id:'r',ordinal:15,scenario:'req-16',outcome:'REVIEW_REQUIRED',body:{request_id:'req-16'},result:{reason:'Field conflict',primary_id:1001,incoming_id:1031,candidate_ids:[1001],before:{1001:deal(1001),1031:deal(1031)},after:{1031:deal(1031)},review_id:'review',evidence:{1001:['contact_id:101']}}});
  assert.equal(item.outcome,'review');
  assert.equal(item.matches[0].id,1001);
  assert.equal(item.after[0].files[0].file_id,501);
  const closed=withReview(item,{status:'RESOLVED',resolution:{action:'merge',primary_id:1001}});
  assert.equal(displayStatus(closed),'manual_merged');
  assert.equal(closed.outcome,'review');
});

test('При неоднозначной группе по умолчанию включены входящая и предложенная основная',()=>{
  const comparison={incoming_id:1031,deals:{1001:deal(1001),1020:deal(1020),1031:deal(1031)}};
  assert.deepEqual(defaultParticipants(comparison,1001),[1031,1001]);
  assert.deepEqual(defaultParticipants(comparison,null),[1031]);
  assert.deepEqual(dealList(comparison.deals).map(value=>value.id),[1001,1020,1031]);
});

test('Селекты передают точные серверные значения, включая пару суммы и валюты',()=>{
  const conflicts={'custom_fields.grade':['G5','G6'],financial:[{opportunity:1500,currency_id:'USD'},{opportunity:0,currency_id:'AED'}],'custom_fields.flag':[true,false]};
  assert.deepEqual(makeChoices(conflicts,{'custom_fields.grade':'1',financial:'1','custom_fields.flag':'1'}),{'custom_fields.grade':'G6',financial:{opportunity:0,currency_id:'AED'},'custom_fields.flag':false});
  assert.throws(()=>makeChoices(conflicts,{}),/Выберите/);
  assert.deepEqual(makeChoices({'custom_fields.grade':['G5',null],financial:[{opportunity:null,currency_id:null}]},{'custom_fields.grade':'1',financial:'0'}),{'custom_fields.grade':null,financial:{opportunity:null,currency_id:null}});
});

test('Сводка и продолжительность получаются непосредственно из истории сервера',()=>{
  const run=parseRun({uid:'r',status:'COMPLETED',total_requests:18,processed_requests:18,started_at:'2026-03-10T00:00:00Z',finished_at:'2026-03-10T00:00:01Z',summary:{CREATED:6,AUTO_MERGED:7,REVIEW_REQUIRED:4,REPLAYED:1,ERROR:0}});
  assert.equal(run.id,'r');assert.equal(run.duration,1000);assert.equal(run.summary.AUTO_MERGED,7);
});
