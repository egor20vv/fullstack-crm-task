import { conflictLabels, fileRoles, pipelineNames, studentLabel } from './serverModel.js';

const fields = [
  ['title','Название'],['category_id','Воронка'],['stage_id','Стадия'],
  ['assigned_by_id','Менеджер'],['closed','Закрыта'],['created_at','Создана'],
  ['updated_at','Изменена'],['source_id','Источник'],['source_description','Описание источника'],
  ['comments','Комментарий'],['version','Версия'],['merged_into_id','Ссылка на основную'],
];

const customLabels = {
  student_name:'Полное имя (поле)',student_first_name:'Имя (поле)',student_last_name:'Фамилия (поле)',
  student_legal_name:'Официальное имя',grade:'Класс',children_enrolling:'Количество детей',
  utm_source:'UTM: источник',utm_campaign:'UTM: кампания',
};

function normalized(value) {
  if(Array.isArray(value))return value.map(normalized);
  if(value!==null&&typeof value==='object')return Object.fromEntries(Object.keys(value).sort().map(key=>[key,normalized(value[key])]));
  return value;
}

export function sameDisplayValue(left,right) {
  return JSON.stringify(normalized(left))===JSON.stringify(normalized(right));
}

export function comparisonRows(deals, metadata={}, conflicts={}) {
  const rows=[];
  const add=(key,label,values,kind='value',description='')=>{
    const different=values.some(value=>!sameDisplayValue(value,values[0]));
    rows.push({key,label,values,kind,description,different,conflict:Object.hasOwn(conflicts,key)});
  };
  add('student_name','Определённое имя',deals.map(deal=>deal?studentLabel(deal):undefined));
  add('financial','Сумма и валюта',deals.map(deal=>deal?{opportunity:deal.opportunity,currency_id:deal.currency_id}:undefined),'financial');
  for(const [key,label] of fields)add(key,label,deals.map(deal=>deal?.[key]),key==='category_id'?'pipeline':'value');
  const keys=[...new Set(deals.flatMap(deal=>Object.keys(deal?.custom_fields||{})))];
  for(const key of keys)add(`custom_fields.${key}`,customLabels[key]||conflictLabels[`custom_fields.${key}`]||key,deals.map(deal=>deal?.custom_fields?.[key]));
  const links=[...new Set(deals.flatMap(deal=>(deal?.contacts||[]).map(link=>link.contact_id)))];
  for(const id of links){
    const contact=metadata.contacts?.[id];
    const name=contact?[contact.first_name,contact.last_name].filter(Boolean).join(' '):'';
    const channels=contact?.communications?.map(channel=>`${channel.kind}: ${channel.value}`).join(' · ')||'';
    add(`contact:${id}`,`Контакт #${id}${name?` · ${name}`:''}`,deals.map(deal=>deal?.contacts?.find(link=>link.contact_id===id)),'contact',channels);
  }
  const files=new Map(deals.flatMap(deal=>(deal?.files||[]).map(ref=>[`${ref.role}:${ref.file_id}`,ref])));
  for(const [key,ref] of files){
    const file=metadata.files?.[ref.file_id];
    add(`file:${key}`,`${fileRoles[ref.role]||ref.role} #${ref.file_id}${file?.name?` · ${file.name}`:''}`,deals.map(deal=>deal?.files?.find(item=>`${item.role}:${item.file_id}`===key)),'file');
  }
  const payments=new Map(deals.flatMap(deal=>(deal?.payments||[]).map(ref=>[JSON.stringify([ref.kind,ref.namespace,ref.external_id]),ref])));
  for(const [key,ref] of payments)add(`payment:${key}`,`Платёж ${ref.kind} · ${ref.external_id}`,deals.map(deal=>deal?.payments?.some(item=>JSON.stringify([item.kind,item.namespace,item.external_id])===key)||undefined),'payment',ref.namespace);
  for(const key of Object.keys(conflicts))if(!rows.some(row=>row.key===key))add(key,conflictLabels[key]||key,deals.map(()=>undefined));
  return rows;
}

export function displayComparisonValue(value,kind) {
  if(value===undefined)return ['contact','file','payment'].includes(kind)?'Нет связи':'Не передано';
  if(value===null)return 'null';
  if(kind==='pipeline')return pipelineNames[value]||String(value);
  if(kind==='financial')return `${value.opportunity??'Не указана'} ${value.currency_id??''}`.trim();
  if(kind==='contact')return `${value.is_primary?'Основной':'Дополнительный'} · порядок ${value.sort??0}`;
  if(kind==='file')return value.is_current?'Текущий документ':'Сохранённая ссылка';
  if(kind==='payment')return 'Связан';
  if(value==='')return 'Пустая строка';
  return typeof value==='object'?JSON.stringify(value):String(value);
}
