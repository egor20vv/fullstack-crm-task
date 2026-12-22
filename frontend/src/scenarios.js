export function scenarioCatalog(mock){
  const body=structuredClone(mock.requests.find(x=>x.body.request_id==='req-16').body);
  return [...mock.requests.map((entry,index)=>({...entry,entries:index===mock.requests.length-1?[mock.requests[0],entry]:[entry]})),{
    scenario:'Две ручные проверки одной сделки · B и C',
    body,
    entries:[
      {scenario:'B · John Smith, класс G6',body:{...structuredClone(body),request_id:'review-B'}},
      {scenario:'C · John Smith, класс G7',body:{...structuredClone(body),request_id:'review-C',opportunity:2500,custom_fields:{...body.custom_fields,grade:'G7'}}},
    ],
    help:'Обе заявки сравниваются со сделкой #1001. Сначала объедините C, затем откройте B: сравнение B устареет. Обновите его и заново выберите значения. Можно проверить и обратный порядок.',
  }];
}
