import React, { useState } from 'react';

const dealFields = [
  ['request_id','ID запроса','text',true], ['title','Название заявки','text',true],
  ['category_id','Воронка','pipeline',true], ['stage_id','Стадия','text'],
  ['created_at','Создана','text'], ['updated_at','Обновлена','text'],
  ['assigned_by_id','ID менеджера','id'], ['source_id','Источник','text'],
  ['source_description','Описание источника','text'], ['opportunity','Сумма','amount'],
  ['currency_id','Валюта','currency'], ['closed','Закрыта','boolean'], ['comments','Комментарий','text'],
];
const customFields = [
  ['student_name','Имя ученика'], ['student_first_name','Имя ученика (отдельно)'],
  ['student_last_name','Фамилия ученика'], ['student_legal_name','Официальное имя ученика'],
  ['children_enrolling','Количество детей','integer'], ['grade','Класс','grade'],
  ['payment_enrollment_id','ID платежа за зачисление'], ['payment_tuition_id','ID платежа за обучение'],
  ['signed_agreement','ID файла договора','id'], ['payment_proof','ID подтверждения оплаты','id'],
  ['birth_certificates','ID документов ученика','ids'], ['academic_transcripts','ID выписок об успеваемости','ids'],
  ['utm_source','UTM: источник'], ['utm_campaign','UTM: кампания'],
];
const contactFields = [['first_name','Имя'],['last_name','Фамилия'],['middle_name','Отчество'],['birthdate','Дата рождения','date'],['assigned_by_id','ID менеджера','id'],['source_id','Источник'],['comments','Комментарий']];
const pipelines = [['1','Sales US'],['2','Sales MENA'],['3','Enrollment'],['4','Duplicates'],['5','Reactivation']];
const own = (value,key) => Object.prototype.hasOwnProperty.call(value || {},key);
const display = value => value === undefined ? 'Не передано' : value === null ? 'null' : value === '' ? 'Пустая строка' : typeof value === 'object' ? JSON.stringify(value) : String(value);
function Field({spec,value,onChange,readOnly,automatic=false}) {
  const [key,title,type='text',required=false] = spec;
  const options = type==='pipeline' ? pipelines : type==='grade' ? ['K',...Array.from({length:12},(_,i)=>`G${i+1}`)].map(x=>[x,x]) : type==='boolean' ? [['true','Да'],['false','Нет']] : null;
  const inputValue = value === undefined || value === null ? '' : Array.isArray(value) ? value.join(', ') : String(value);
  return <label className="request-field"><span>{title}{required&&!readOnly?' *':''}<small>{key}</small></span>{readOnly||automatic ? <input disabled value={automatic ? (value || 'Автоматически при создании') : options?.find(([k])=>k===String(value))?.[1] || display(value)}/> : options ? <select required={required} value={inputValue} onChange={e=>onChange(e.target.value===''?undefined:type==='pipeline'?Number(e.target.value):type==='boolean'?e.target.value==='true':e.target.value)}><option value="">Не указано</option>{options.map(([id,text])=><option key={id} value={id}>{text}</option>)}</select> : <input required={required} type={['id','integer','amount'].includes(type)?'number':type==='date'?'date':'text'} min={type==='id'?1:0} step={type==='amount'?'0.01':1} pattern={type==='currency'?'[A-Z]{3}':type==='ids'?'[1-9][0-9]*(,\\s*[1-9][0-9]*)*':undefined} placeholder={type==='ids'?'Например: 503, 504':undefined} value={inputValue} onChange={e=>{const v=e.target.value;onChange(v===''?(required?'':undefined):['id','integer','amount'].includes(type)?Number(v):type==='ids'?v:v);}}/>}</label>;
}
function ExtraFields({value,known}) { return Object.entries(value||{}).filter(([k])=>!known.includes(k)).map(([key,v])=><Field key={key} spec={[key,key]} value={v} readOnly/>); }
export function RequestFields({value,onChange,readOnly=false,contacts=[]}) {
  const set = (key,v) => onChange({...value,[key]:v});
  const links = Array.isArray(value?.contacts) ? value.contacts : [];
  const updateLink = (index,link) => set('contacts',links.map((x,i)=>i===index?link:x));
  if (!value || typeof value!=='object' || Array.isArray(value)) return <p>Тело запроса не является объектом. Исходное значение доступно в JSON.</p>;
  return <div className="request-fields"><h3>Заявка</h3><div className="field-grid">{dealFields.map(spec=><Field key={spec[0]} spec={spec} value={value[spec[0]]} readOnly={readOnly} automatic={!readOnly&&['stage_id','created_at','updated_at'].includes(spec[0])} onChange={v=>set(spec[0],v)}/>)}<ExtraFields value={value} known={[...dealFields.map(x=>x[0]),'contacts','custom_fields']}/></div>
    <h3>Ученик и дополнительные поля</h3><div className="field-grid">{customFields.map(spec=><Field key={spec[0]} spec={spec} value={value.custom_fields?.[spec[0]]} readOnly={readOnly} onChange={v=>set('custom_fields',{...value.custom_fields,[spec[0]]:v})}/>)}<ExtraFields value={value.custom_fields} known={customFields.map(x=>x[0])}/></div>
    <h3>Контакты <span className="count">{links.length}</span></h3>
    {links.map((link,index)=>{
      const contact = link.contact || {};
      const updateContact = (key,v)=>updateLink(index,{...link,contact:{...contact,[key]:v}});
      return <section className="contact-card" key={index}><div className="contact-heading"><strong>Контакт {index+1}{link.is_primary?' · основной':''}</strong>{!readOnly&&<div className="actions"><button type="button" className="chip" onClick={()=>set('contacts',links.map((x,i)=>({...x,is_primary:i===index})))}>Сделать основным</button>{links.length>1&&<button type="button" className="chip" onClick={()=>{const rest=links.filter((_,i)=>i!==index);if(link.is_primary)rest[0]={...rest[0],is_primary:true};set('contacts',rest.map((x,i)=>({...x,sort:i})));}}>Удалить</button>}</div>}</div>
      {!readOnly&&<label className="request-field"><span>Способ указания контакта</span><select value={own(contact,'id')?'existing':'new'} onChange={e=>updateLink(index,{...link,contact:e.target.value==='existing'?{id:contacts[0]?.id}: {phones:[{value_type:'MOBILE',value:''}]}})}><option value="new">Новый контакт</option><option value="existing">Существующий контакт</option></select></label>}
      {own(contact,'id')&&!readOnly?<label className="request-field"><span>Существующий контакт</span><select required value={contact.id||''} onChange={e=>updateContact('id',Number(e.target.value))}>{contacts.map(c=><option key={c.id} value={c.id}>#{c.id} · {[c.first_name,c.last_name].filter(Boolean).join(' ')}</option>)}</select></label>:null}
      <div className="field-grid">{readOnly&&own(contact,'id')&&<Field spec={['id','ID контакта']} value={contact.id} readOnly/>}{(!own(contact,'id')||readOnly)&&contactFields.filter(spec=>!own(contact,'id')||own(contact,spec[0])).map(spec=><Field key={spec[0]} spec={spec} value={contact[spec[0]]} readOnly={readOnly} onChange={v=>updateContact(spec[0],v)}/>)}{readOnly&&<><Field spec={['is_primary','Основной контакт']} value={link.is_primary} readOnly/><Field spec={['sort','Порядок']} value={link.sort} readOnly/></>}<ExtraFields value={contact} known={['id',...contactFields.map(x=>x[0]),'phones','emails','im']}/></div>
      {['phones','emails','im'].map(channel=>{
        const entries=Array.isArray(contact[channel])?contact[channel]:[];
        const title={phones:'Телефоны',emails:'Электронная почта',im:'Мессенджеры'}[channel];
        const update=(i,key,v)=>updateContact(channel,entries.map((x,j)=>i===j?{...x,[key]:v}:x));
        return (!own(contact,'id')||entries.length>0)&&<div className="communications" key={channel}><h4>{title}</h4>{entries.map((entry,i)=><div className="communication-row" key={i}><label className="request-field"><span>Тип</span>{readOnly?<input disabled value={display(entry.value_type)}/>:<select value={entry.value_type} onChange={e=>update(i,'value_type',e.target.value)}>{(channel==='phones'?['MOBILE','WORK','HOME','OTHER']:['WORK','HOME','OTHER']).map(t=><option key={t}>{t}</option>)}</select>}</label><label className="request-field"><span>{channel==='phones'?'Номер':channel==='emails'?'Адрес':'Аккаунт'}</span><input disabled={readOnly} required={!readOnly} type={!readOnly&&channel==='emails'?'email':'text'} value={readOnly?display(entry.value):entry.value||''} onChange={e=>update(i,'value',e.target.value)}/></label>{!readOnly&&<button aria-label={`Удалить ${title.toLowerCase()} ${i+1}`} className="icon-button" type="button" onClick={()=>updateContact(channel,entries.filter((_,j)=>i!==j))}>×</button>}</div>)}{!readOnly&&<button type="button" className="button" onClick={()=>updateContact(channel,[...entries,{value_type:channel==='phones'?'MOBILE':'HOME',value:''}])}>＋ {title}</button>}{readOnly&&!entries.length&&<p className="muted">{own(contact,channel)?'Пустой список':'Не передано'}</p>}</div>;
      })}
      {readOnly&&own(contact,'id')&&<p className="muted">В запросе передана ссылка на контакт. Поля человека не добавляются к исходному запросу.</p>}
    </section>;})}
    {!readOnly&&<button type="button" className="button" onClick={()=>set('contacts',[...links,{contact:{phones:[{value_type:'MOBILE',value:''}]},is_primary:links.length===0,sort:links.length}])}>＋ Добавить контакт</button>}
  </div>;
}
export function RequestView({value}) {
  const [mode,setMode]=useState('json');
  return <><div className="request-mode" role="group" aria-label="Представление заявки"><button type="button" className={mode==='json'?'chip chosen':'chip'} onClick={()=>setMode('json')}>JSON</button><button type="button" className={mode==='data'?'chip chosen':'chip'} onClick={()=>setMode('data')}>Данные</button></div>{mode==='json'?<pre>{JSON.stringify(value,null,2)}</pre>:<RequestFields value={value} readOnly/>}</>;
}
export function CreateRequest({contacts,onSubmit,onClose}) {
  const [value,setValue]=useState(()=>({request_id:crypto.randomUUID(),title:'Online application',category_id:1,stage_id:'NEW',contacts:[{contact:{phones:[{value_type:'MOBILE',value:''}]},is_primary:true,sort:0}],custom_fields:{}}));
  const [error,setError]=useState('');
  function submit(e) {
    e.preventDefault();
    if(!value.request_id?.trim()) {setError('Укажите непустой request_id.');return;}
    if(value.contacts.some(x=>!x.contact.id&&!x.contact.first_name?.trim()&&!x.contact.last_name?.trim()&&!['phones','emails','im'].some(k=>x.contact[k]?.some(c=>c.value.trim())))){setError('Каждому новому контакту нужны имя или способ связи.');return;}
    const body=structuredClone(value);
    for (const key of ['birth_certificates','academic_transcripts']) if(typeof body.custom_fields[key]==='string') body.custom_fields[key]=[...new Set(body.custom_fields[key].split(',').map(x=>Number(x.trim())))];
    body.stage_id='NEW';body.created_at=new Date().toISOString().replace(/\.\d{3}Z$/,'Z');
    delete body.updated_at;
    onSubmit(JSON.parse(JSON.stringify(body)));
  }
  return <div className="overlay" onClick={onClose}><section className="detail-modal" role="dialog" aria-modal="true" aria-label="Добавить заявку" onClick={e=>e.stopPropagation()}><form onSubmit={submit}><div className="panel-title"><div><h2>Добавить заявку</h2><p>Заполните данные. Заявка будет обработана отдельным запуском.</p></div><button autoFocus type="button" className="icon-button" aria-label="Закрыть" onClick={onClose}>×</button></div><div className="detail-content"><p>Стадия NEW и время создания назначаются автоматически при отправке. Время обновления заполняется системой.</p><RequestFields value={value} onChange={setValue} contacts={contacts}/>{error&&<p className="form-error" role="alert">{error}</p>}</div><div className="modal-actions"><button type="button" className="button" onClick={onClose}>Отмена</button><button className="button primary" type="submit">Создать и запустить →</button></div></form></section></div>;
}
