import React, { useEffect, useState } from 'react';
import dealSchema from '../../docs/raw_task/deal.schema.json';
import contactSchema from '../../docs/raw_task/contact.schema.json';
import { validateRequest, normalizeForm, parseDraft, defaultCurrencies } from './requestModel';
import { api } from './api';

const dealFields = [
  ['request_id','ID запроса','text',true], ['title','Название заявки','text',true],
  ['category_id','Воронка','pipeline',true], ['stage_id','Стадия','stage',true],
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
  ['signed_agreement','Договор','file'], ['payment_proof','Подтверждение оплаты','file'],
  ['birth_certificates','Документы ученика','files'], ['academic_transcripts','Выписки об успеваемости','files'],
  ['utm_source','UTM: источник'], ['utm_campaign','UTM: кампания'],
];
const contactFields = [['first_name','Имя'],['last_name','Фамилия'],['middle_name','Отчество'],['birthdate','Дата рождения','date'],['assigned_by_id','ID менеджера','id'],['source_id','Источник'],['comments','Комментарий']];
const pipelines = [['1','Sales US'],['2','Sales MENA'],['3','Enrollment'],['4','Duplicates'],['5','Reactivation']];
const stages = [['NEW','Новая'],['CONTACTED','Связались'],['IN_PROGRESS','В работе'],['DEMO_SCHEDULED','Урок назначен'],['PAYMENT_PENDING','Ожидает оплаты'],['WON','Успешная'],['LOST','Проиграна'],['DUPLICATE','Дубликат']];
const defaultReferences={stages:stages.map(([id])=>id),currencies:defaultCurrencies};
const own = (value,key) => Object.prototype.hasOwnProperty.call(value || {},key);
const display = value => value === undefined ? 'Не передано' : value === null ? 'null' : value === '' ? 'Пустая строка' : typeof value === 'object' ? JSON.stringify(value) : String(value);
function Field({spec,value,onChange,readOnly,automatic=false,files=[],referenceData=defaultReferences}) {
  const [key,title,type='text',required=false] = spec;
  const fileOptions=files.map(file=>[String(file.id),`#${file.id} · ${file.name}`]);
  const options = type==='pipeline' ? pipelines : type==='stage'?referenceData.stages.map(id=>[id,stages.find(([key])=>key===id)?.[1]||id]) : type==='currency'?referenceData.currencies.map(code=>[code,code]) : type==='file'||type==='files'?fileOptions : type==='grade' ? ['K',...Array.from({length:12},(_,i)=>`G${i+1}`)].map(x=>[x,x]) : type==='boolean' ? [['true','Да'],['false','Нет']] : null;
  const nullable=['grade','file'].includes(type);
  const inputValue = value === undefined || value === null ? '' : Array.isArray(value) ? value.join(', ') : String(value);
  return <label className="request-field"><span>{title}{required&&!readOnly?' *':''}<small>{key}</small></span>{readOnly||automatic ? <input disabled value={automatic ? (value || 'Автоматически при создании') : options?.find(([k])=>k===String(value))?.[1] || display(value)}/> : type==='files' ? <><select multiple size={Math.min(5,Math.max(2,fileOptions.length))} value={Array.isArray(value)?value.map(String):[]} onChange={e=>onChange(Array.from(e.target.selectedOptions,option=>Number(option.value)))}>{fileOptions.map(([id,text])=><option key={id} value={id}>{text}</option>)}</select><button type="button" className="chip" onClick={()=>onChange(undefined)}>Не передавать поле</button></> : options ? <select required={required} value={value===null&&nullable?'__NULL__':inputValue} onChange={e=>onChange(e.target.value===''?undefined:e.target.value==='__NULL__'?null:['pipeline','file'].includes(type)?Number(e.target.value):type==='boolean'?e.target.value==='true':e.target.value)}><option value="">Не указано</option>{nullable&&<option value="__NULL__">null</option>}{inputValue&&!options.some(([id])=>id===inputValue)&&<option value={inputValue}>{inputValue} (введено в JSON)</option>}{options.map(([id,text])=><option key={id} value={id}>{text}</option>)}</select> : <input required={required} type={['id','integer','amount'].includes(type)?'number':type==='date'?'date':'text'} min={type==='id'?1:0} step={type==='amount'?'0.01':1} value={inputValue} onChange={e=>{const v=e.target.value;onChange(v===''?(required?'':undefined):['id','integer','amount'].includes(type)?Number(v):v);}}/>}</label>;
}
function ExtraFields({value,known}) { return Object.entries(value||{}).filter(([k])=>!known.includes(k)).map(([key,v])=><Field key={key} spec={[key,key]} value={v} readOnly/>); }
export function RequestFields({value,onChange,readOnly=false,contacts=[],files=[],referenceData=defaultReferences}) {
  const set = (key,v) => onChange({...value,[key]:v});
  const links = Array.isArray(value?.contacts) ? value.contacts : [];
  const updateLink = (index,link) => set('contacts',links.map((x,i)=>i===index?link:x));
  if (!value || typeof value!=='object' || Array.isArray(value)) return <p>Тело запроса не является объектом. Исходное значение доступно в JSON.</p>;
  return <div className="request-fields"><h3>Заявка</h3><div className="field-grid">{dealFields.map(spec=><Field key={spec[0]} spec={spec} value={value[spec[0]]} readOnly={readOnly} referenceData={referenceData} automatic={!readOnly&&['created_at','updated_at'].includes(spec[0])} onChange={v=>set(spec[0],v)}/>)}<ExtraFields value={value} known={[...dealFields.map(x=>x[0]),'contacts','custom_fields']}/></div>
    <h3>Ученик и дополнительные поля</h3><div className="field-grid">{customFields.map(spec=><Field key={spec[0]} spec={spec} value={value.custom_fields?.[spec[0]]} readOnly={readOnly} files={files} onChange={v=>set('custom_fields',{...value.custom_fields,[spec[0]]:v})}/>)}<ExtraFields value={value.custom_fields} known={customFields.map(x=>x[0])}/></div>
    <h3>Контакты <span className="count">{links.length}</span></h3>
    {links.map((link,index)=>{
      const contact = link.contact || {};
      const available=contacts.filter(candidate=>!links.some((item,i)=>i!==index&&item.contact?.id===candidate.id));
      const updateContact = (key,v)=>updateLink(index,{...link,contact:{...contact,[key]:v}});
      return <section className="contact-card" key={index}><div className="contact-heading"><strong>Контакт {index+1}{link.is_primary?' · основной':''}</strong>{!readOnly&&<div className="actions"><button type="button" className="chip" onClick={()=>set('contacts',links.map((x,i)=>({...x,is_primary:i===index})))}>Сделать основным</button>{links.length>1&&<button type="button" className="chip" onClick={()=>{const rest=links.filter((_,i)=>i!==index);if(link.is_primary)rest[0]={...rest[0],is_primary:true};set('contacts',rest.map((x,i)=>({...x,sort:i})));}}>Удалить</button>}</div>}</div>
      {!readOnly&&<label className="request-field"><span>Способ указания контакта</span><select value={own(contact,'id')?'existing':'new'} onChange={e=>updateLink(index,{...link,contact:e.target.value==='existing'?{id:available[0]?.id}: {phones:[{value_type:'MOBILE',value:''}]}})}><option value="new">Новый контакт</option><option disabled={!available.length&&!own(contact,'id')} value="existing">Существующий контакт</option></select></label>}
      {own(contact,'id')&&!readOnly?<label className="request-field"><span>Существующий контакт</span><select required value={contact.id||''} onChange={e=>updateContact('id',e.target.value?Number(e.target.value):undefined)}><option value="">Выберите контакт</option>{contact.id&&!available.some(c=>c.id===contact.id)&&<option value={contact.id}>#{contact.id} · недоступен или уже выбран</option>}{available.map(c=><option key={c.id} value={c.id}>#{c.id} · {[c.first_name,c.last_name].filter(Boolean).join(' ')}</option>)}</select></label>:null}
      <div className="field-grid">{readOnly&&own(contact,'id')&&<Field spec={['id','ID контакта']} value={contact.id} readOnly/>}{(!own(contact,'id')||readOnly)&&contactFields.filter(spec=>!own(contact,'id')||own(contact,spec[0])).map(spec=><Field key={spec[0]} spec={spec} value={contact[spec[0]]} readOnly={readOnly} onChange={v=>updateContact(spec[0],v)}/>)}{readOnly&&<><Field spec={['is_primary','Основной контакт']} value={link.is_primary} readOnly/><Field spec={['sort','Порядок']} value={link.sort} readOnly/></>}<ExtraFields value={contact} known={['id',...contactFields.map(x=>x[0]),'phones','emails','im']}/></div>
      {['phones','emails','im'].map(channel=>{
        const entries=Array.isArray(contact[channel])?contact[channel]:[];
        const title={phones:'Телефоны',emails:'Электронная почта',im:'Мессенджеры'}[channel];
        const update=(i,key,v)=>updateContact(channel,entries.map((x,j)=>i===j?{...x,[key]:v}:x));
        return (!own(contact,'id')||entries.length>0)&&<div className="communications" key={channel}><h4>{title}</h4>{entries.map((entry,i)=><div className="communication-row" key={i}><label className="request-field"><span>Тип</span>{readOnly?<input disabled value={display(entry.value_type)}/>:<select value={entry.value_type} onChange={e=>update(i,'value_type',e.target.value)}>{(channel==='phones'?['MOBILE','WORK','HOME','OTHER']:['WORK','HOME','OTHER']).map(t=><option key={t}>{t}</option>)}</select>}</label><label className="request-field"><span>{channel==='phones'?'Номер':channel==='emails'?'Адрес':'Аккаунт'}</span><input disabled={readOnly} required={!readOnly} type={!readOnly&&channel==='emails'?'email':'text'} value={readOnly?display(entry.value):entry.value||''} onChange={e=>update(i,'value',e.target.value)}/></label>{channel==='im'&&(!readOnly||own(entry,'provider'))&&<label className="request-field"><span>Провайдер</span><input disabled={readOnly} value={readOnly?display(entry.provider):entry.provider||''} onChange={e=>update(i,'provider',e.target.value||undefined)} placeholder="Telegram"/></label>}{!readOnly&&<button aria-label={`Удалить ${title.toLowerCase()} ${i+1}`} className="icon-button" type="button" onClick={()=>updateContact(channel,entries.filter((_,j)=>i!==j))}>×</button>}</div>)}{!readOnly&&<button type="button" className="button" onClick={()=>updateContact(channel,[...entries,{value_type:channel==='phones'?'MOBILE':'HOME',value:''}])}>＋ {title}</button>}{readOnly&&!entries.length&&<p className="muted">{own(contact,channel)?'Пустой список':'Не передано'}</p>}</div>;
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
export function CreateRequest({contacts,files,onSubmit,onClose}) {
  const [value,setValue]=useState(()=>({request_id:crypto.randomUUID(),title:'Online application',category_id:1,stage_id:'NEW',created_at:new Date().toISOString().replace(/\.\d{3}Z$/,'Z'),contacts:[{contact:{phones:[{value_type:'MOBILE',value:''}]},is_primary:true,sort:0}],custom_fields:{}}));
  const [text,setText]=useState(()=>JSON.stringify(value,null,2));
  const [mode,setMode]=useState('data');
  const [referenceData,setReferenceData]=useState(null);
  const [referenceError,setReferenceError]=useState('');
  useEffect(()=>{let active=true;api.referenceData().then(data=>{if(active)setReferenceData(data);}).catch(error=>{if(active)setReferenceError(error.message);});return()=>{active=false;};},[]);
  const validate=body=>validateRequest(body,dealSchema,contactSchema,referenceData);
  const parsed=parseDraft(text,validate);
  function updateForm(next){
    const normalized=normalizeForm(next);
    setValue(normalized);setText(JSON.stringify(normalized,null,2));
  }
  function updateJson(next){
    setText(next);
    const result=parseDraft(next,validate);
    if(!result.errors.length)setValue(result.value);
  }
  function submit(e){e.preventDefault();if(!parsed.errors.length)onSubmit(parsed.value);}
  return <div className="overlay" onClick={onClose}><section className="detail-modal" role="dialog" aria-modal="true" aria-label="Добавить заявку" onClick={e=>e.stopPropagation()}><form noValidate onSubmit={submit}><div className="panel-title"><div><h2>Добавить заявку</h2><p>Форма и JSON — два представления одной заявки. Отправка создаёт отдельный запуск.</p></div><button autoFocus type="button" className="icon-button" aria-label="Закрыть" onClick={onClose}>×</button></div><div className="detail-content"><div className="request-mode" role="group" aria-label="Способ ввода"><button type="button" className={mode==='data'?'chip chosen':'chip'} onClick={()=>{if(!parsed.errors.length)setValue(parsed.value);setMode('data');}}>Данные</button><button type="button" className={mode==='json'?'chip chosen':'chip'} onClick={()=>setMode('json')}>JSON</button></div>
      {mode==='json'?<textarea className="json-editor" aria-label="JSON заявки" spellCheck="false" value={text} onChange={e=>updateJson(e.target.value)}/>:<><p>По умолчанию используется стадия NEW. Время создания и обновления заполняется системой.</p>{parsed.errors.length>0&&parsed.value!==undefined&&JSON.stringify(normalizeForm(value))!==JSON.stringify(parsed.value)?<p>Исправьте JSON для синхронизации формы. Последняя корректная модель не заменяется некорректными данными.</p>:parsed.value===undefined?<p>JSON не разобран. Исправьте его во вкладке JSON.</p>:<RequestFields value={value} onChange={updateForm} contacts={contacts} files={files} referenceData={referenceData||defaultReferences}/>}</>}
      {referenceError&&<p role="alert" className="form-error">Не удалось загрузить справочники: {referenceError}</p>}
      <div className={parsed.errors.length?'validation-errors':'validation-ok'} role="status" aria-live="polite">{parsed.errors.length?<><strong>Заявка пока не готова к отправке</strong><ul>{parsed.errors.map((error,i)=><li key={i}>{error}</li>)}</ul></>:<span>✓ Формат заявки корректен. Данные и JSON синхронизированы.</span>}</div>
    </div><div className="modal-actions"><button type="button" className="button" onClick={onClose}>Отмена</button><button disabled={parsed.errors.length>0} className="button primary" type="submit">Создать и запустить →</button></div></form></section></div>;
}
