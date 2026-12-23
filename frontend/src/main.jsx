import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import mock from './data/mock.json';
import { api, pageSize } from './api';
import { candidateLabel, conflictLabels, dealList, defaultParticipants, evidencePresentation, fileRoles, identitySource, makeChoices, parseItem, parseRun, pipelineNames, studentLabel, withReview } from './serverModel';
import { DealComparison, SnapshotChanges } from './DealComparison';
import { displayStatus, displayOutcomes, outcomes } from './resultStatus';
import { CreateRequest, RequestView } from './RequestForm';
import { buildScenarioCatalog, scenarioLabel } from './scenarioCatalog';
import './styles.css';

const catalog = buildScenarioCatalog(mock.requests);
const parseDelivery = item => parseItem({...item, scenario:scenarioLabel(item,catalog)});
const date = value => value ? new Date(value).toLocaleString('ru-RU', { day:'2-digit', month:'short', year:'numeric', hour:'2-digit', minute:'2-digit', second:'2-digit' }) : '—';
const duration = value => value == null ? '—' : `${(value / 1000).toFixed(1)} с`;
const label = value => value === undefined ? 'Не передано' : value === null ? 'null' : value === '' ? 'Пустая строка' : typeof value === 'object' ? JSON.stringify(value) : String(value);
const errorText = error => Array.isArray(error.detail) ? error.detail.map(item => `${item.loc?.join('.')}: ${item.msg}`).join('; ') : error.message;
const groups = [['all','Все'],['review','На проверку'],['merged','Автообъединения'],['manual_merged','Объединено вручную'],['distinct','Разные сделки'],['resolved','Проверка закрыта'],['created','Новые'],['error','Ошибки'],['repeated','Повторы']];

function Badge({value}) { return <span className={`badge ${value}`}>{displayOutcomes[value] || value}</span>; }
function Json({value}) { return <pre>{JSON.stringify(value, null, 2)}</pre>; }
function DealCard({deal}) { return <div className="candidate"><strong>#{deal.id} · {studentLabel(deal)}</strong>{identitySource(deal)&&<span className={deal.student_identity?.conflict?'evidence-warning':''}>{identitySource(deal)}{deal.student_identity?.conflict&&deal.student_identity.alternatives?.length>0?` · ${deal.student_identity.alternatives.join(' / ')}`:''}</span>}<span>{pipelineNames[deal.category_id] || deal.category_id} · {deal.stage_id} · менеджер {deal.assigned_by_id ?? '—'} · v{deal.version}</span><span>Класс: {label(deal.custom_fields?.grade)} · сумма: {label(deal.opportunity)} {deal.currency_id || ''}</span>{deal.merged_into_id && <span>Основная сделка #{deal.merged_into_id}</span>}</div>; }
function CandidateEvidence({item,deal}) {
  return <section className="evidence-card"><div className="candidate-disposition">{candidateLabel(item,deal.id)}</div><DealCard deal={deal}/><ul className="evidence-list">{(item.evidence[deal.id]||[]).map((value,index)=>{const entry=evidencePresentation(value);return <li key={index} className={`evidence-${entry.tone}`}><span aria-hidden="true">{{match:'✓',warning:'!',different:'×',neutral:'•'}[entry.tone]}</span>{entry.text}</li>;})}</ul></section>;
}
function DecisionHistory({item}) {
  const resolution=item.resolution;
  return <><section className="candidate"><strong>Первоначальное решение системы</strong><Badge value={item.outcome}/><span>{date(item.finishedAt)} · {item.reason}</span>{item.primaryId&&<span>Основная на момент обработки #{item.primaryId}</span>}</section>
    {resolution&&<section className="candidate"><strong>{resolution.action==='already_merged'?'Автоматическое завершение проверки':'Последующее решение менеджера'}</strong><Badge value={displayStatus(item)}/><span>ID операции: {resolution.operation_id}</span>{resolution.primary_id&&<span>Основная сделка #{resolution.primary_id}</span>}{Object.entries(resolution.choices||{}).map(([field,value])=><span key={field}>{conflictLabels[field]||field}: {choiceLabel(field,value)}</span>)}<details><summary>Сохранённое решение и снимки данных</summary><Json value={resolution}/></details></section>}
  </>;
}
function choiceLabel(field,value) {
  if(value===null || (field==='financial' && value?.opportunity===null && value?.currency_id===null)) return 'Очистить значение';
  if(field==='financial') return `${label(value?.opportunity)} ${value?.currency_id || 'Валюта не указана'}`;
  return label(value);
}

function ReviewPane({review, participants, primaryId, choices, busy, stale, error, onParticipants, onPrimary, onChoice, onRefresh, onResolve}) {
  const deals = dealList(review?.deals);
  const eligible = review?.allowed_primary_ids || [];
  const distinctPairs = review?.distinct_pairs || [];
  const mergeBlocked = Boolean(review?.merge_blocked_reason);
  const conflicts = review?.conflicts || {};
  const allChosen = Object.keys(conflicts).every(field => choices[field] !== undefined && choices[field] !== '');
  return <section className="review-box"><h3>Ручная проверка · актуальные сделки</h3>
    {!review && <p>{busy ? 'Загрузка актуального сравнения…' : 'Сравнение пока недоступно.'}</p>}
    {stale && <div className="error-notice" role="alert">Сравнение устарело. Обновите данные и заново подтвердите решение.<button className="button" disabled={busy} onClick={onRefresh}>Обновить сравнение</button></div>}
    {review?.status === 'RESOLVED' && <p>{review.resolution?.action==='already_merged'?`Участники уже объединены в сделку #${review.resolution.primary_id}. Проверка закрыта.`:'Проверка уже закрыта. Результат сохранён на сервере.'}</p>}
    {review?.status !== 'RESOLVED' && review && <>
      <p>Выберите участников и значения конфликтующих полей. Сервер определяет основную сделку, при равном приоритете можно выбрать её вручную.</p>
      <div className="comparison">{deals.map(deal => <div key={deal.id}>
        <label className="participant"><input type="checkbox" checked={participants.includes(deal.id)} disabled={busy || stale || deal.id===review.incoming_id} onChange={event => onParticipants(event.target.checked ? [...participants,deal.id] : participants.filter(id=>id!==deal.id))}/>{deal.id===review.incoming_id?'Входящая сделка':'Включить в объединение'}</label><DealCard deal={deal}/>
      </div>)}</div>
      {deals.length<2 ? <div className="callout">Записи уже относятся к одной актуальной сделке. Повторное объединение не требуется.</div> : <>
        {eligible.length===1?<p><strong>Основная сделка · #{eligible[0]}</strong><br/>{{'Active Enrollment has priority':'Приоритет активной Enrollment','Existing active sales process has priority':'Сохраняется действующий процесс продажи с учётом стадии и даты создания','Only eligible active deal':'Единственная допустимая активная сделка'}[review.primary_reason]}</p>:<label>Основная сделка<select value={primaryId ?? ''} disabled={busy || stale || !eligible.length} onChange={event=>onPrimary(Number(event.target.value))}><option value="">Выберите основную сделку</option>{eligible.map(id=>{const deal=deals.find(item=>item.id===id);return <option value={id} key={id}>#{id} · {deal ? studentLabel(deal) : ''}</option>;})}</select></label>}
        {participants.length<2&&<p>Для объединения выберите ещё одну сделку.</p>}
        {mergeBlocked&&<div role="alert" className="error-notice"><span>Нельзя объединить выбранную группу. Ранее были признаны разными сделки {distinctPairs.map(([left,right])=>`#${left} и #${right}`).join(', ')}. Измените состав группы.</span></div>}
        {participants.length>=2&&!eligible.length&&!mergeBlocked&&<p>В выбранной группе нет допустимой основной сделки. Измените состав группы.</p>}
        <DealComparison deals={deals} metadata={review} conflicts={conflicts} choices={choices} onChoice={onChoice} disabled={busy||stale||mergeBlocked} participants={participants} primaryId={primaryId}/>
        <div className="actions"><button className="button" disabled={busy||stale} onClick={()=>onResolve(false)}>Это разные сделки</button><button className="button primary" disabled={busy||stale||mergeBlocked||participants.length<2||!eligible.includes(primaryId)||!allChosen} onClick={()=>onResolve(true)}>Подтвердить объединение</button></div>
        {deals.length>2&&<p className="muted">Решение «разные сделки» относится ко всем кандидатам этой проверки.</p>}
      </>}
    </>}
    {error&&<p className="form-error" role="alert">{error}</p>}
  </section>;
}

function DealLinks({deal, contacts, files}) {
  return <section className="contact-card"><DealCard deal={deal}/><h4>Контакты</h4>
    {deal.contacts.map(link=>{const contact=contacts[link.contact_id];return <div className="candidate" key={link.contact_id}><strong>#{link.contact_id} · {contact?[contact.first_name,contact.last_name].filter(Boolean).join(' ')||'Контакт':'Контакт'} {link.is_primary?'· основной':''}</strong>{contact?.communications?.map((channel,index)=><span key={index}>{channel.kind} · {channel.value}{channel.provider?` · ${channel.provider}`:''}</span>)}</div>;})}
    <h4>Файлы</h4>{deal.files?.length?deal.files.map(ref=>{const file=files[ref.file_id];return <div className="candidate" key={`${ref.role}:${ref.file_id}`}><strong>▤ {fileRoles[ref.role]||ref.role} · #{ref.file_id}{ref.is_current?' · текущий':''}</strong><span>{file?.name||'Документ'} {file?.size!==undefined?`· ${file.size.toLocaleString('ru-RU')} байт`:''}</span></div>;}):<p>Нет ссылок на файлы.</p>}
    <h4>Платёжные ссылки</h4>{deal.payments?.length?deal.payments.map(ref=><div className="candidate" key={`${ref.kind}:${ref.namespace}:${ref.external_id}`}><strong>{ref.kind==='enrollment'?'Зачисление':'Обучение'} · {ref.external_id}</strong><span>{ref.namespace}</span></div>):<p>Нет платёжных ссылок.</p>}</section>;
}

function DetailFiles({runId,before,after}) {
  const ids=[...new Set([...before,...after].map(deal=>deal.id))].sort((a,b)=>a-b).join(',');
  const [metadata,setMetadata]=useState(null);
  const [error,setError]=useState('');
  useEffect(()=>{
    let active=true;setMetadata(null);setError('');
    const requests=ids?ids.split(',').map(id=>api.dealDetails(runId,Number(id))):[];
    Promise.all(requests).then(details=>{
      if(!active)return;
      setMetadata({contacts:Object.assign({},...details.map(item=>item.contacts)),files:Object.assign({},...details.map(item=>item.files)),historical:Object.assign({},...details.map(item=>item.historical)),current:[...new Map(details.map(item=>[item.current.uid.value,{...item.current,id:item.current.uid.value}])).values()]});
    }).catch(problem=>{if(active)setError(errorText(problem));});
    return()=>{active=false;};
  },[runId,ids]);
  if(error)return <p role="alert" className="form-error">{error}</p>;
  if(!metadata)return <p>Загрузка контактов и документов…</p>;
  const cards=deals=>deals.map(deal=><DealLinks key={deal.id} deal={deal} contacts={metadata.contacts} files={metadata.files}/>);
  return <><h3>До обработки</h3>{cards(before)}<h3>После обработки</h3>{cards(after)}{metadata.current.length>0&&<><h3>Актуальные основные сделки</h3>{metadata.current.map(deal=><details key={deal.id}><summary>#{deal.id} · {studentLabel(deal)} · v{deal.version}</summary><DealLinks deal={deal} contacts={metadata.contacts} files={metadata.files}/><Json value={deal}/></details>)}</>}{Object.keys(metadata.historical).length>0&&<><h3>Исторические связанные сделки</h3>{dealList(metadata.historical).map(deal=><details key={deal.id}><summary>#{deal.id} · {studentLabel(deal)} · {deal.stage_id}</summary><DealLinks deal={deal} contacts={metadata.contacts} files={metadata.files}/><Json value={deal}/></details>)}</>}<p className="muted">Данные контактов и метаданные документов получены из PostgreSQL.</p></>;
}
function App() {
  const [runs,setRuns]=useState([]);
  const [activeId,setActiveId]=useState(null);
  const [page,setPage]=useState('workspace');
  const [filter,setFilter]=useState('all');
  const [query,setQuery]=useState('');
  const [busy,setBusy]=useState(false);
  const [progress,setProgress]=useState(null);
  const [loading,setLoading]=useState(true);
  const [more,setMore]=useState(false);
  const [connected,setConnected]=useState(null);
  const [detail,setDetail]=useState(null);
  const [tab,setTab]=useState('decision');
  const [creating,setCreating]=useState(false);
  const [preview,setPreview]=useState(null);
  const [error,setError]=useState('');
  const [choices,setChoices]=useState({});
  const [review,setReview]=useState(null);
  const [reviewBusy,setReviewBusy]=useState(false);
  const [resolving,setResolving]=useState(false);
  const [reviewError,setReviewError]=useState('');
  const [stale,setStale]=useState(false);
  const [participants,setParticipants]=useState([]);
  const [primaryId,setPrimaryId]=useState(null);
  const reviewSequence=useRef(0);
  const runSequence=useRef(0);
  const run=runs.find(item=>item.id===activeId);
  const results=run?.results||[];
  const selected=results.find(item=>item.id===detail);

  function upsertRun(updated) {
    setRuns(previous=>[updated,...previous.filter(item=>item.id!==updated.id)].sort((a,b)=>Date.parse(b.startedAt)-Date.parse(a.startedAt)));
  }
  function updateResult(runId,resultId,comparison) {
    setRuns(previous=>previous.map(item=>item.id!==runId?item:{...item,results:item.results?.map(result=>result.id===resultId?withReview(result,comparison):result)}));
  }
  async function loadRun(id) {
    const token=++runSequence.current;
    setLoading(true);setActiveId(id);setDetail(null);setError('');
    try {
      let metadata=await api.getRun(id);
      let items=await api.listItems(id);
      while(['QUEUED','RUNNING'].includes(metadata.status)){
        if(token!==runSequence.current)return;
        setBusy(true);setProgress({processed:metadata.processed_requests,total:metadata.total_requests});
        upsertRun(parseRun(metadata,items.filter(item=>item.ordinal<metadata.processed_requests).map(parseDelivery)));setLoading(false);
        await new Promise(resolve=>setTimeout(resolve,200));
        const next=await api.getRun(id);
        if(next.processed_requests!==metadata.processed_requests)items=[...items,...await api.listItems(id,items.at(-1)?.ordinal)];
        metadata=next;
      }
      if(token!==runSequence.current)return;
      items=[...items,...await api.listItems(id,items.at(-1)?.ordinal)];
      let loaded=items.map(parseDelivery);
      const reviews=loaded.filter(item=>item.reviewId);
      for(let offset=0;offset<reviews.length;offset+=8){
        const chunk=reviews.slice(offset,offset+8);
        const statuses=await Promise.allSettled(chunk.map(item=>api.comparison(id,item.reviewId)));
        const found=new Map(statuses.flatMap((status,index)=>status.status==='fulfilled'?[[chunk[index].id,status.value]]:[]));
        loaded=loaded.map(item=>found.has(item.id)?withReview(item,found.get(item.id)):item);
      }
      if(token===runSequence.current){upsertRun(parseRun(metadata,loaded));setConnected(true);}
      return metadata;
    } catch (problem) { if(token===runSequence.current)setError(errorText(problem)); }
    finally {if(token===runSequence.current){setLoading(false);setProgress(null);setBusy(false);}}
  }
  async function loadHistory(before=null) {
    const token=runSequence.current;
    try {
      const page=await api.listRuns(before);
      const mapped=page.map(item=>parseRun(item));
      setConnected(true);setMore(page.length===pageSize);
      setRuns(previous=>{const merged=new Map(previous.map(item=>[item.id,item]));mapped.forEach(item=>{const old=merged.get(item.id);merged.set(item.id,{...old,...item,results:old?.results});});return [...merged.values()].sort((a,b)=>Date.parse(b.startedAt)-Date.parse(a.startedAt));});
      if(!before&&token===runSequence.current){if(mapped.length)await loadRun(mapped[0].id);else setLoading(false);}
    } catch(problem){setConnected(false);setError(errorText(problem));setLoading(false);}
  }
  useEffect(()=>{loadHistory();},[]);

  async function execute(payload,total) {
    if(busy)return;
    let token=++runSequence.current;
    setBusy(true);setProgress({processed:0,total});setError('');setPage('workspace');setFilter('all');setQuery('');setDetail(null);
    try {const response=await api.startRun(payload);upsertRun(parseRun(response));if(token!==runSequence.current)return;const loadingRun=loadRun(response.uid);token=runSequence.current;const finished=await loadingRun;if(token===runSequence.current&&finished?.status==='FAILED')setError('Запуск завершился с ошибкой. Проверьте результаты обработки.');}
    catch(problem){if(token===runSequence.current)setError(errorText(problem));}
    finally{if(token===runSequence.current){setBusy(false);setProgress(null);}}
  }
  function single(index){execute({bodies:catalog[index].entries.map(entry=>entry.body)},catalog[index].entries.length);}
  function closeDetail(){if(resolving)return;++reviewSequence.current;setDetail(null);setReview(null);setReviewError('');setReviewBusy(false);}
  function acceptComparison(snapshot,result,selection,preferred){
    setReview(snapshot);setStale(false);setChoices({});setParticipants(selection);
    const ids=snapshot.allowed_primary_ids||[];
    setPrimaryId(ids.length===1?ids[0]:ids.includes(preferred)?preferred:null);
    updateResult(run.id,result.id,snapshot);
  }
  async function loadComparison(result,selection=undefined,preferred=undefined){
    const token=++reviewSequence.current;
    setReviewBusy(true);setReviewError('');setChoices({});
    try{
      let snapshot=await api.comparison(run.id,result.reviewId,selection);
      const chosen=selection||defaultParticipants(snapshot,result.primaryId);
      if(!selection && snapshot.status!=='RESOLVED' && chosen.length!==dealList(snapshot.deals).length){snapshot=await api.comparison(run.id,result.reviewId,chosen);}
      if(token===reviewSequence.current){acceptComparison(snapshot,result,chosen,preferred);}
    }catch(problem){if(token===reviewSequence.current){setReviewError(errorText(problem));setStale(true);}}
    finally{if(token===reviewSequence.current)setReviewBusy(false);}
  }
  function open(id){
    const result=results.find(item=>item.id===id);
    if(!result)return;
    setDetail(id);setTab('decision');setChoices({});setReview(null);setStale(false);setReviewError('');setParticipants([]);setPrimaryId(null);
    ++reviewSequence.current;
    if(result.reviewId)loadComparison(result);
  }
  function refreshReview(){if(selected?.reviewId)loadComparison(selected);}
  function selectParticipants(ids){if(!selected)return;setParticipants(ids);loadComparison(selected,ids,primaryId);}
  async function resolve(merge){
    if(!selected?.reviewId||!review||stale||resolving||reviewBusy)return;
    let payload={operation_id:crypto.randomUUID(),action:merge?'merge':'distinct',expected_versions:review.versions};
    try{if(merge){payload={...payload,primary_deal_id:primaryId,participant_ids:participants,choices:makeChoices(review.conflicts,choices)};}}
    catch(problem){setReviewError(problem.message);return;}
    setResolving(true);setReviewError('');
    try{
      const resolution=await api.resolveReview(run.id,selected.reviewId,payload);
      const next={...review,status:'RESOLVED',resolution};setReview(next);updateResult(run.id,selected.id,next);setChoices({});
    }catch(problem){if(problem.status===409){setStale(true);setChoices({});setReviewError('Данные изменились во время проверки. Обновите сравнение.');}else setReviewError(errorText(problem));}
    finally{setResolving(false);}
  }
  const counts=Object.fromEntries(Object.keys(displayOutcomes).map(key=>[key,results.filter(item=>displayStatus(item)===key).length]));
  const visible=results.filter(item=>(filter==='all'||displayStatus(item)===filter)&&`${item.scenario} ${item.request?.request_id||''}`.toLowerCase().includes(query.toLowerCase()));
  const statusSummary=[['CREATED','Новые'],['AUTO_MERGED','Автообъединения'],['REVIEW_REQUIRED','На проверку'],['REPLAYED','Повторы'],['ERROR','Ошибки']];
  const shownProgress=progress||(page==='workspace'&&run?{processed:run.processed,total:run.total}:null);
  return <div className="shell"><aside><a className="brand" href="#" onClick={event=>{event.preventDefault();setPage('workspace');}}><span className="brand-icon">к</span>контур<span className="brand-dot">.</span></a><div className="workspace-label">LEGACY SCHOOL <span>CRM</span></div><nav>{[['workspace','▦','Обзор запусков'],['scenarios','▷','Сценарии'],['history','◷','История']].map(([key,icon,title])=><button key={key} className={page===key?'nav active':'nav'} onClick={()=>setPage(key)}><span>{icon}</span>{title}{key==='scenarios'&&<small>{catalog.length}</small>}</button>)}</nav><div className="sidebar-bottom"><span className="avatar">LS</span><div>Legacy School<small>Контроль качества данных</small></div></div></aside>
  <div className="main"><header><div>Рабочее пространство <span>/</span> <strong>Контроль дубликатов</strong></div><span className={`environment ${connected===false?'offline':''}`}><i/>{connected===null?'Подключение к API':connected?'API подключён':'API недоступен'}</span></header><main>
  <div className="page-heading"><div className="eyebrow">КАЧЕСТВО ДАННЫХ</div><div className="heading-row"><div><h1>{page==='history'?'История запусков':page==='scenarios'?'Сценарии проверки':'Контроль дубликатов'}</h1><p>Обработка заявок и разрешение конфликтов</p></div><div className="actions"><button className="button" disabled={busy} onClick={()=>setCreating(true)}>＋ Добавить</button><button className="button primary" disabled={busy} onClick={()=>execute({bodies:catalog.map(entry=>entry.body)},catalog.length)}>{busy?'Выполняется…':'▷ Запустить все'} <span>{catalog.length}</span></button></div></div></div>
  {error&&<div role="alert" className="error-notice"><span>{error}</span><button aria-label="Закрыть сообщение" onClick={()=>setError('')}>×</button></div>}
  {connected===false&&<div className="callout"><p>Не удалось подключиться к серверу. Проверьте запуск бэкенда.</p><button className="button" onClick={()=>{setLoading(true);setError('');loadHistory();}}>Повторить подключение</button></div>}
  {shownProgress&&<div className="progress-panel" role="status">Обработано <strong>{shownProgress.processed} из {shownProgress.total}</strong><progress aria-label="Количество обработанных заявок" value={shownProgress.processed} max={shownProgress.total||1}/><p>{progress?'Результаты обновляются по мере обработки.':run?.status==='FAILED'?'Запуск завершился с ошибкой.':run?.status==='COMPLETED'?'Запуск завершён.':'Запуск в обработке.'}</p></div>}
  {page==='workspace'&&<>
    <div className="stats">{statusSummary.map(([key,title])=><div className="stat" key={key}><span>{title}</span><strong>{run?.summary[key]??0}</strong><small>Первоначальные результаты</small></div>)}</div>
    <section className="panel"><div className="panel-title"><div><h2>Результаты обработки <span className="count">{run?.processed||0}</span></h2><p>{run?`${run.title} · ${date(run.startedAt)} · ${duration(run.duration)}`:'Запустите сценарии, чтобы увидеть решения системы'}</p></div><span className="repeat-note">Повторные доставки: <b>{run?.summary.REPLAYED??0}</b></span></div><div className="toolbar"><div className="filters">{groups.map(([key,title])=><button key={key} className={filter===key?'chip chosen':'chip'} onClick={()=>setFilter(key)}>{title} <span className="count">{key==='all'?results.length:counts[key]}</span></button>)}</div><input aria-label="Поиск сценария" placeholder="⌕ Найти сценарий или ID" value={query} onChange={event=>setQuery(event.target.value)}/></div>
    <div className="table-wrap"><table><thead><tr><th>СЦЕНАРИЙ</th><th>РЕЗУЛЬТАТ</th><th>СДЕЛКИ</th><th>ПРИЧИНА РЕШЕНИЯ</th><th>ВРЕМЯ</th><th/></tr></thead><tbody>{visible.map(item=><tr key={item.id}><td><button className="row-link" onClick={()=>open(item.id)}>{item.scenario}</button><small className="mono">{item.request?.request_id||'Без ID'}</small></td><td><Badge value={displayStatus(item)}/>{item.resolution&&<small className="resolved">Исходно: {outcomes[item.outcome]}</small>}</td><td className="mono">{[...new Set([item.resolution?.primary_id,item.primaryId,item.incomingId,...item.after.map(deal=>deal.id),...dealList(item.resolution?.after).map(deal=>deal.id)].filter(Boolean))].map(id=><span className="deal-id" key={id}>#{id}</span>)}</td><td className="reason">{item.reason}</td><td className="mono muted">{item.duration==null?'—':`${item.duration} мс`}</td><td><button className="icon-button" aria-label={`Открыть ${item.scenario}`} onClick={()=>open(item.id)}>↗</button></td></tr>)}</tbody></table></div>
    {!visible.length&&<div className="empty"><h3>{loading?'Загрузка результатов…':run?'Совпадений с фильтром нет':'Готово к первому запуску'}</h3>{!loading&&!run&&<button className="button" disabled={busy} onClick={()=>setPage('scenarios')}>Посмотреть сценарии →</button>}</div>}<div className="panel-footer"><span>Первоначально на проверке: {run?.summary.REVIEW_REQUIRED??0}. Открыто: {counts.review}. Исходные решения сохранены.</span><span>Источник: PostgreSQL</span></div></section>
  </>}
  {page==='scenarios'&&<section className="panel"><div className="panel-title"><div><h2>Библиотека сценариев <span className="count">{catalog.length}</span></h2><p>Каждый запуск начинается с исходного набора. Повтор первой заявки выполняется вместе с оригиналом.</p></div></div><div className="scenario-grid">{catalog.map((entry,index)=><article className="scenario" key={index}><div><span className="scenario-number">{String(index+1).padStart(2,'0')}</span><span className="mono muted">{entry.body.request_id}</span></div><h3>{entry.scenario}</h3><p>{entry.body.custom_fields?.student_name||'Имя в поле не указано'}</p><div className="actions"><button className="button" onClick={()=>setPreview(index)}>Просмотреть</button><button className="button" disabled={busy} onClick={()=>single(index)}>▷ Запустить сценарий</button></div></article>)}</div></section>}
  {page==='history'&&<section className="panel"><div className="panel-title"><div><h2>Сохранённые запуски <span className="count">{runs.length}</span></h2><p>История хранится в PostgreSQL и доступна после обновления страницы.</p></div><button className="button" disabled={loading} onClick={()=>loadHistory()}>Обновить</button></div>{!runs.length?<div className="empty"><h3>{loading?'Загрузка…':'История пока пуста'}</h3></div>:runs.map(item=><button key={item.id} className="history-row" onClick={()=>{setPage('workspace');setFilter('all');setQuery('');loadRun(item.id);}}><span className="history-icon">◷</span><div><strong>{item.title}</strong><small>{date(item.startedAt)} · {duration(item.duration)} · {item.processed} из {item.total} запросов · {{QUEUED:"В очереди",RUNNING:"Выполняется",COMPLETED:"Завершён",FAILED:"Ошибка"}[item.status]||item.status}</small></div><div className="history-badges">{statusSummary.map(([key,title])=><span key={key}>{title}: {item.summary[key]??0}</span>)}</div><span>→</span></button>)}{more&&<div className="panel-footer"><button className="button" onClick={()=>loadHistory(runs.at(-1)?.id)}>Загрузить ещё</button></div>}</section>}
  <footer>КОНТУР / LEGACY SCHOOL<span>Модуль контроля дубликатов</span></footer></main></div>
  {selected&&<div className="overlay" onClick={closeDetail}><section className="detail-modal" role="dialog" aria-modal="true" aria-label="Подробности решения" onClick={event=>event.stopPropagation()}><div className="panel-title"><div><div className="eyebrow">{selected.request?.request_id}</div><h2>{selected.scenario}</h2></div><button autoFocus className="icon-button" aria-label="Закрыть" disabled={resolving} onClick={closeDetail}>×</button></div><div className="detail-tabs">{[['decision','Решение'],['request','Запрос'],['data','До и после'],['files','Контакты и файлы'],['audit','История']].map(([key,title])=><button key={key} className={tab===key?'chip chosen':'chip'} onClick={()=>setTab(key)}>{title}</button>)}</div><div className="detail-content">
    {tab==='decision'&&<><Badge value={displayStatus(selected)}/>{selected.resolution&&<p>Первоначальное решение: {outcomes[selected.outcome]}</p>}<h3>{selected.reason}</h3>{selected.errorCode&&<p className="mono">{selected.errorCode}</p>}
      <div className="callout"><strong>{selected.primaryId?`${selected.outcome==='review'?'Предложенная основная сделка':'Основная сделка на момент обработки'} #${selected.primaryId}`:'Основная сделка не выбрана'}</strong>{selected.primaryReason&&<p>{selected.primaryReason}</p>}{selected.resolution?.primary_id&&<p>Основная после решения #{selected.resolution.primary_id}</p>}</div>
      {selected.before.find(deal=>deal.id===selected.incomingId)&&<><h3>Входящая заявка</h3><DealCard deal={selected.before.find(deal=>deal.id===selected.incomingId)}/></>}
      {Object.keys(selected.conflicts).length>0&&<section><h3>Первоначальные конфликты</h3>{Object.entries(selected.conflicts).map(([field,values])=><p key={field}>{conflictLabels[field]||field}: {values.map(value=>choiceLabel(field,value)).join(' / ')}</p>)}</section>}
      <h3>Найденные кандидаты ({selected.candidateIds.length})</h3>{selected.matches.map(deal=><CandidateEvidence key={deal.id} item={selected} deal={deal}/>)}
      {selected.reviewId&&<ReviewPane review={review} participants={participants} primaryId={primaryId} choices={choices} busy={reviewBusy||resolving||busy} stale={stale} error={reviewError} onParticipants={selectParticipants} onPrimary={setPrimaryId} onChoice={(key,value)=>setChoices(previous=>({...previous,[key]:value}))} onRefresh={refreshReview} onResolve={resolve}/>}
    </>}
    {tab==='request'&&<RequestView key={selected.id} value={selected.request}/>}
    {tab==='data'&&<><h3>Первоначальная обработка</h3><SnapshotChanges before={selected.before} after={selected.after}/>{selected.resolution&&<><h3>Ручное решение</h3><SnapshotChanges before={dealList(selected.resolution.before)} after={dealList(selected.resolution.after)}/></>}</>}
    {tab==='files'&&<><h3>Первоначальная обработка</h3><DetailFiles runId={run.id} before={selected.before} after={selected.after}/>{selected.resolution?.action==='merge'&&<><h3>Ручное объединение</h3><DetailFiles runId={run.id} before={dealList(selected.resolution.before)} after={dealList(selected.resolution.after)}/></>}</>}
    {tab==='audit'&&<DecisionHistory item={selected}/>}
  </div></section></div>}
  {creating&&<CreateRequest contacts={mock.initial_state.contacts} files={mock.initial_state.files} onClose={()=>setCreating(false)} onSubmit={body=>{setCreating(false);execute({body},1);}}/>}
  {preview!==null&&<div className="overlay" onClick={()=>setPreview(null)}><section className="detail-modal" role="dialog" aria-modal="true" aria-label="Просмотр сценария" onClick={event=>event.stopPropagation()}><div className="panel-title"><div><div className="eyebrow">{catalog[preview].body.request_id}</div><h2>{catalog[preview].scenario}</h2><p>Исходные данные сценария.</p></div><button autoFocus className="icon-button" aria-label="Закрыть" onClick={()=>setPreview(null)}>×</button></div><div className="detail-content">{catalog[preview].entries.map((entry,index)=><div key={`${preview}-${index}`}><h3>{entry.scenario}</h3><RequestView value={entry.body}/></div>)}</div><div className="modal-actions"><button className="button" onClick={()=>setPreview(null)}>Закрыть</button><button className="button primary" disabled={busy} onClick={()=>{const index=preview;setPreview(null);single(index);}}>▷ Запустить сценарий</button></div></section></div>}
  </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
