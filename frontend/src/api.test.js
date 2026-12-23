import { test } from 'node:test';
import assert from 'node:assert/strict';
import { api, ApiError, pageSize } from './api.js';

const jsonResponse = (value,status=200) => new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}});

test('Доставки загружаются по курсору до конца списка', async context=>{
  const called=[];
  context.mock.method(globalThis,'fetch',async url=>{
    called.push(url);
    return jsonResponse(called.length===1?Array.from({length:pageSize},(_,ordinal)=>({ordinal})): [{ordinal:pageSize}]);
  });
  const results=await api.listItems('run');
  assert.equal(results.length,pageSize+1);
  assert.equal(called[1],`/api/runs/run/items?limit=${pageSize}&after_ordinal=${pageSize-1}`);
});

test('Промежуточный опрос получает только новые доставки',async context=>{
  const called=[];
  context.mock.method(globalThis,'fetch',async url=>{called.push(url);return jsonResponse([{ordinal:8}]);});
  assert.deepEqual(await api.listItems('run',7),[{ordinal:8}]);
  assert.equal(called[0],`/api/runs/run/items?limit=${pageSize}&after_ordinal=7`);
});

test('Запуск возвращает ID для опроса прогресса, данные сделки читаются по ID запуска',async context=>{
  const called=[];
  context.mock.method(globalThis,'fetch',async (url,options)=>{called.push({url,options});return jsonResponse({uid:'run',status:'QUEUED'});});
  const payload={bodies:[{request_id:'req-01'},{request_id:'req-01'}]};
  assert.equal((await api.startRun(payload)).status,'QUEUED');
  assert.deepEqual(JSON.parse(called[0].options.body),payload);
  await api.getRun('run');
  await api.dealDetails('run',1001);
  assert.deepEqual(called.map(item=>item.url),['/api/runs?wait=false','/api/runs/run','/api/runs/run/deals/1001/details']);
});

test('Выбранные участники и версии передаются на сервер, конфликт 409 не скрывается', async context=>{
  const called=[];
  context.mock.method(globalThis,'fetch',async (url,options)=>{
    called.push({url,options});
    if(options.method==='POST')return jsonResponse({detail:{code:'STALE_COMPARISON',comparison:{versions:{1001:2}}}},409);
    return jsonResponse({versions:{1001:1,1016:1},conflicts:{}});
  });
  await api.comparison('run','review',[1001,1016]);
  assert.equal(called[0].url,'/api/runs/run/reviews/review/comparison?participant_ids=1001&participant_ids=1016');
  const payload={operation_id:'op',action:'merge',expected_versions:{1001:1,1016:1},participant_ids:[1001,1016],primary_deal_id:1001,choices:{}};
  await assert.rejects(api.resolveReview('run','review',payload),error=>error instanceof ApiError&&error.status===409&&error.detail.code==='STALE_COMPARISON');
  assert.deepEqual(JSON.parse(called[1].options.body),payload);
});
