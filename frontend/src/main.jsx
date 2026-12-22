import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import mock from '../../raw_task/mock.json';
import { createState, processRequest, clone, outcomes, documents } from './demo';
import './styles.css';
import { comparison, isStale, resolveReview, fieldValue } from './review';
import { scenarioCatalog } from './scenarios';
const catalog = scenarioCatalog(mock);
const allEntries = [...mock.requests, ...catalog.at(-1).entries];
import { CreateRequest, RequestView } from './RequestForm';

const storageKey = 'kontur.crm.demo.runs.v1';
const date = value => new Date(value).toLocaleString('ru-RU', { day:'2-digit', month:'short', hour:'2-digit', minute:'2-digit' });
const label = value => value === undefined ? 'Не передано' : value === null ? 'null' : value === '' ? 'Пустая строка' : typeof value === 'object' ? JSON.stringify(value) : String(value);
function Badge({value}) { return <span className={`badge ${value}`}>{outcomes[value] || value}</span>; }
function Json({value}) { return <pre>{JSON.stringify(value, null, 2)}</pre>; }
function App() {
  const [runs, setRuns] = useState(() => { try { const data = JSON.parse(localStorage.getItem(storageKey) || '[]'); return Array.isArray(data) ? data : []; } catch { return []; } });
  const [activeId, setActiveId] = useState(null);
  const [page, setPage] = useState('workspace');
  const [filter, setFilter] = useState('all');
  const [query, setQuery] = useState('');
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(null);
  const [detail, setDetail] = useState(null);
  const [tab, setTab] = useState('decision');
  const [custom, setCustom] = useState(false);
  const [creating, setCreating] = useState(false);
  const [preview, setPreview] = useState(null);
  const [input, setInput] = useState(JSON.stringify(mock.requests[0].body, null, 2));
  const [error, setError] = useState('');
  const [choices, setChoices] = useState({});
  const [review, setReview] = useState(null);
  const [stale, setStale] = useState(false);
  const run = runs.find(x => x.id === activeId) || runs[0];
  const selected = run?.results.find(x => x.id === detail);
  function persist(next) { setRuns(next); try { localStorage.setItem(storageKey, JSON.stringify(next)); } catch { setError('Не удалось сохранить историю: хранилище браузера заполнено. Текущие результаты доступны до обновления страницы.'); } }
  async function execute(entries, title) {
    setBusy(true); setError(''); setCustom(false); setPage('workspace'); setFilter('all'); setQuery(''); setDetail(null);
    const startedAt = new Date().toISOString(); const id = crypto.randomUUID(); const results = []; const state = createState(mock.initial_state);
    setProgress({ done:0, total:entries.length });
    try {
      for (const entry of entries) {
        await new Promise(resolve => setTimeout(resolve, 85));
        try { const result=processRequest(entry,state); if(result.outcome==='review') result.comparison=comparison(state,result); results.push(result); } catch (e) { results.push({ id:crypto.randomUUID(), scenario:entry.scenario, request:entry.body, outcome:'error', reason:e.message, duration:0, matches:[], before:[], after:[], evidence:[], conflicts:[] }); }
        setProgress({ done:results.length, total:entries.length });
      }
      persist([{ id, title, startedAt, duration:Date.now()-Date.parse(startedAt), results, state, actions:[] }, ...runs]); setActiveId(id);
    } finally { setBusy(false); setProgress(null); }
  }
  function single(index) { execute(catalog[index].entries, catalog[index].scenario); }
  function open(id) {
    const result=run.results.find(x=>x.id===id);
    setDetail(id);setTab('decision');setChoices({});setError('');
    const snapshot=result.comparison || (run.state ? comparison(run.state,result) : null);
    setReview(snapshot);setStale(result.outcome==='review'&&run.state&&isStale(run.state,snapshot));
  }
  function refreshReview(targetId) {
    const snapshot=comparison(run.state,selected,targetId || review?.target.id);
    setReview(snapshot);setStale(false);setChoices({});setError('');
  }
  function resolve(merge) {
    if(!selected || selected.resolution || !run.state) return;
    const response=resolveReview(run.state,selected,review,choices,merge);
    if(response.status==='stale'){setStale(true);setChoices({});setError('Данные изменились. Обновите сравнение и подтвердите решение заново.');return;}
    if(response.status==='invalid'){setError('Выберите значения всех конфликтующих полей.');return;}
    if(response.status!=='ok'){setError('Эти сделки уже объединены или проверка закрыта.');return;}
    const action=response.action;
    persist(runs.map(r=>r.id!==run.id?r:{...r,state:response.state,actions:[...r.actions,action],results:r.results.map(x=>x.id===selected.id?{...x,resolution:action}:x)}));
    setError('');
  }
  const counts = Object.fromEntries(Object.keys(outcomes).map(k => [k,run?.results.filter(x => x.outcome === k).length || 0]));
  const visible = run?.results.filter(x => (filter === 'all' || x.outcome === filter) && `${x.scenario} ${x.request?.request_id || ''}`.toLowerCase().includes(query.toLowerCase())) || [];
  return <div className="shell">
    <aside><a className="brand" href="#" onClick={e=>{e.preventDefault();setPage('workspace');}}><span className="brand-icon">к</span>контур<span className="brand-dot">.</span></a><div className="workspace-label">LEGACY SCHOOL <span>CRM</span></div><nav>{[['workspace','▦','Обзор запусков'],['scenarios','▷','Сценарии'],['history','◷','История']].map(([key,icon,title])=><button key={key} className={page===key?'nav active':'nav'} onClick={()=>setPage(key)}><span>{icon}</span>{title}{key==='scenarios'&&<small>{catalog.length}</small>}</button>)}</nav><div className="sidebar-bottom"><span className="avatar">LS</span><div>Legacy School<small>Контроль качества данных</small></div></div></aside>
    <div className="main"><header><div>Рабочее пространство <span>/</span> <strong>Контроль дубликатов</strong></div><span className="environment"><i/>Локальный прототип</span></header>
    <main><div className="page-heading"><div className="eyebrow">КАЧЕСТВО ДАННЫХ</div><div className="heading-row"><div><h1>{page==='history'?'История запусков':page==='scenarios'?'Сценарии проверки':'Контроль дубликатов'}</h1><p>Каждая заявка — на своём месте. Каждое решение — с объяснением.</p></div><div className="actions"><button className="button" disabled={busy} onClick={()=>{setError('');setCustom(true);}}>＋ Свой JSON</button><button className="button" disabled={busy} onClick={()=>{setError('');setCreating(true);}}>＋ Добавить</button><button className="button primary" disabled={busy} onClick={()=>execute(allEntries,'Все сценарии')}>{busy?'Выполняется…':'▷ Запустить все'} <span>{allEntries.length}</span></button></div></div></div>
    <div className="demo-notice"><span>DEMO</span> Реальные тестовые данные · предварительные правила · история в этом браузере. API и PostgreSQL пока не подключены.</div>
    {error&&<div role="alert" className="error-notice">{error}<button aria-label="Закрыть сообщение" onClick={()=>setError('')}>×</button></div>}
    {progress&&<div className="progress-panel" role="status">Обработка заявок <strong>{progress.done} из {progress.total}</strong><progress value={progress.done} max={progress.total}/></div>}
    {page==='workspace'&&<>
      <div className="stats">{[['all','Обработано','Все запросы запуска'],['created','Новые сделки','Самостоятельные заявки'],['merged','Объединено','По предварительным правилам'],['review','Нужна проверка','Требуют решения человека'],['error','Ошибки','Не удалось обработать']].map(([key,title,subtitle])=><div key={key} className={`stat ${key}`}><span>{title}<span className="stat-symbol">{key==='review'?'◈':key==='merged'?'⇄':'↗'}</span></span><strong>{key==='all'?run?.results.length||0:counts[key]}</strong><small>{subtitle}</small></div>)}</div>
      <section className="panel"><div className="panel-title"><div><h2>Результаты обработки <span className="count">{run?.results.length||0}</span></h2><p>{run?`${run.title} · ${date(run.startedAt)} · ${(run.duration/1000).toFixed(1)} с`:'Запустите сценарии, чтобы увидеть решения системы'}</p></div><span className="repeat-note">Повторные доставки: <b>{counts.repeated}</b></span></div><div className="toolbar"><div className="filters">{[['all','Все'],['review','На проверку'],['merged','Объединённые'],['created','Новые'],['error','Ошибки'],['repeated','Повторы']].map(([key,title])=><button key={key} className={filter===key?'chip chosen':'chip'} onClick={()=>setFilter(key)}>{title}</button>)}</div><input aria-label="Поиск сценария" placeholder="⌕  Найти сценарий или ID" value={query} onChange={e=>setQuery(e.target.value)}/></div>
      <div className="table-wrap"><table><thead><tr><th>СЦЕНАРИЙ</th><th>РЕЗУЛЬТАТ</th><th>СДЕЛКИ</th><th>ПРИЧИНА РЕШЕНИЯ</th><th>ВРЕМЯ</th><th/></tr></thead><tbody>{visible.map(x=><tr key={x.id}><td><button className="row-link" onClick={()=>open(x.id)}>{x.scenario}</button><small className="mono">{x.request?.request_id || 'Без ID'}</small></td><td><Badge value={x.outcome}/>{x.resolution&&<small className="resolved">Проверено вручную</small>}</td><td className="mono">{[...new Set([x.primaryId,x.incomingId].filter(Boolean))].map(id=><span className="deal-id" key={id}>#{id}</span>)}</td><td className="reason">{x.reason}</td><td className="mono muted">{x.duration} мс</td><td><button className="icon-button" aria-label={`Открыть ${x.scenario}`} onClick={()=>open(x.id)}>↗</button></td></tr>)}</tbody></table></div>{!visible.length&&<div className="empty"><span>◎</span><h3>{run?'Совпадений с фильтром нет':'Готово к первому запуску'}</h3><p>{run?'Измените фильтр или поисковый запрос.':'Сценарии проверят контакты, платежи, документы и повторные заявки.'}</p>{!run&&<button className="button" disabled={busy} onClick={()=>setPage('scenarios')}>Посмотреть сценарии →</button>}</div>}<div className="panel-footer"><span>Исходное решение сохраняется после ручной проверки</span><span>Источник: mock.json</span></div></section>
      <div className="info-grid"><div><span className="info-icon">⇄</span><h3>Одна семья ≠ один ученик</h3><p>Совпадение контактов помогает найти кандидатов, но не доказывает дублирование сделки.</p></div><div><span className="info-icon">◷</span><h3>Каждый запуск независим</h3><p>Новая копия исходных данных. Предыдущие результаты остаются в истории браузера.</p></div><div><span className="info-icon">◈</span><h3>Сомнения видны сразу</h3><p>Конфликтующие значения доступны для сравнения и ручного решения.</p></div></div>
    </>}
    {page==='scenarios'&&<section className="panel"><div className="panel-title"><div><h2>Библиотека сценариев <span className="count">{catalog.length}</span></h2><p>Каждый одиночный запуск начинается с initial_state. Повтор первой заявки запускается вместе с оригиналом.</p></div></div><div className="scenario-grid">{catalog.map((entry,index)=><article className="scenario" key={index}><div><span className="scenario-number">{String(index+1).padStart(2,'0')}</span><span className="mono muted">{entry.body.request_id}</span></div><h3>{entry.scenario}</h3><p>{entry.help || entry.body.custom_fields.student_name || 'Имя в поле не указано'}</p><div className="actions"><button className="button" onClick={()=>setPreview(index)}>Просмотреть</button><button className="button" disabled={busy} onClick={()=>single(index)}>▷ Запустить сценарий</button></div></article>)}</div></section>}
    {page==='history'&&<section className="panel"><div className="panel-title"><div><h2>Сохранённые запуски <span className="count">{runs.length}</span></h2><p>Локальная история этого браузера. Очистка данных сайта удалит её.</p></div></div>{!runs.length?<div className="empty"><h3>История пока пуста</h3><p>Запустите один сценарий или весь набор.</p></div>:runs.map(r=><button key={r.id} className="history-row" onClick={()=>{setActiveId(r.id);setPage('workspace');setFilter('all');setQuery('');}}><span className="history-icon">◷</span><div><strong>{r.title}</strong><small>{date(r.startedAt)} · {(r.duration/1000).toFixed(1)} с · {r.results.length} запросов · {r.actions.length} ручных действий</small></div><div className="history-badges">{Object.keys(outcomes).filter(k=>r.results.some(x=>x.outcome===k)).map(k=><span key={k}><Badge value={k}/> {r.results.filter(x=>x.outcome===k).length}</span>)}</div><span>→</span></button>)}</section>}
    <footer>КОНТУР / LEGACY SCHOOL<span>Модуль контроля дубликатов · 0.1</span></footer></main></div>
    {custom&&<div className="overlay" onClick={()=>!busy&&setCustom(false)}><section className="modal" role="dialog" aria-modal="true" aria-label="Собственная заявка" onClick={e=>e.stopPropagation()}><div className="panel-title"><div><h2>Собственная заявка</h2><p>Вставьте тело body без обёртки scenario. Будет создан отдельный запуск.</p></div><button autoFocus className="icon-button" aria-label="Закрыть" onClick={()=>setCustom(false)}>×</button></div><textarea aria-label="JSON заявки" spellCheck="false" value={input} onChange={e=>setInput(e.target.value)}/>{error&&<p className="form-error" role="alert">{error}</p>}<div className="modal-actions"><button className="button" onClick={()=>setCustom(false)}>Отмена</button><button className="button primary" onClick={()=>{try {const body=JSON.parse(input);setError('');execute([{scenario:'Собственный JSON',body}],'Собственный JSON');}catch{setError('Некорректный JSON. Проверьте кавычки, запятые и скобки.');}}}>Запустить →</button></div></section></div>}
    {selected&&<div className="overlay" onClick={()=>setDetail(null)}><section className="detail-modal" role="dialog" aria-modal="true" aria-label="Подробности решения" onClick={e=>e.stopPropagation()}><div className="panel-title"><div><div className="eyebrow">{selected.request?.request_id}</div><h2>{selected.scenario}</h2></div><button autoFocus className="icon-button" aria-label="Закрыть" onClick={()=>setDetail(null)}>×</button></div><div className="detail-tabs">{[['decision','Решение'],['request','Запрос'],['data','До и после'],['files','Контакты и файлы'],['audit','История']].map(([key,title])=><button key={key} className={tab===key?'chip chosen':'chip'} onClick={()=>setTab(key)}>{title}</button>)}</div><div className="detail-content">
    {tab==='decision'&&<><Badge value={selected.outcome}/><h3>{selected.reason}</h3>{selected.evidence.map((x,i)=><p key={i}>✓ {x}</p>)}<div className="callout"><strong>Выбор основной сделки</strong><p>{selected.selection || 'Основная существующая сделка не выбрана. При неоднозначности требуется ручное решение.'}</p></div><h3>Найденные кандидаты ({selected.matches.length})</h3>{selected.matches.map(d=><div className="candidate" key={d.id}><strong>#{d.id} · {d.custom_fields.student_name}</strong><span>Воронка {d.category_id} · {d.stage_id} · менеджер {d.assigned_by_id}</span></div>)}
    {selected.outcome==='review'&&!selected.resolution&&<div className="review-box"><h3>Ручная проверка · актуальные сделки</h3><p>Демонстрация серверного контракта: версии проверяются перед применением. Исходные снимки запуска остаются неизменными.</p>
      {!run.state?<p>Для старого запуска нет состояния сделок. Запустите сценарий заново.</p>:<>
      {stale&&<div className="error-notice" role="alert">Сравнение устарело: другая проверка изменила связанную сделку. Старый выбор сброшен.<button className="button" onClick={()=>refreshReview()}>Обновить сравнение</button></div>}
      {review&&<><div className="comparison"><div className="candidate"><strong>Основная #{review.target.id} · v{review.target.version}</strong><span>Класс: {label(review.target.custom_fields.grade)} · сумма: {label(review.target.opportunity)}</span></div><div className="candidate"><strong>Входящая #{review.donor.id} · v{review.donor.version}</strong><span>Класс: {label(review.donor.custom_fields.grade)} · сумма: {label(review.donor.opportunity)}</span></div></div>
      <label>Основная сделка<select disabled={stale} value={review.target.id} onChange={e=>refreshReview(Number(e.target.value))}>{selected.matches.filter(d=>![4,5].includes(d.category_id)&&!['LOST','WON','DUPLICATE'].includes(d.stage_id)).map(d=><option key={d.id} value={d.id}>#{d.id} · {d.custom_fields.student_name}</option>)}</select></label>
      {review.alreadyMerged?<div className="callout">Обе записи уже относятся к одной сделке. Повторное объединение не требуется.</div>:<>{review.conflicts.map(k=><label key={k}>{k==='grade'?'Класс':'Сумма'}<select disabled={stale} value={choices[k]||''} onChange={e=>setChoices({...choices,[k]:e.target.value})}><option value="">Выберите значение</option><option value="existing">Из основной: {label(fieldValue(review.target,k))}</option><option value="incoming">Из входящей: {label(fieldValue(review.donor,k))}</option></select></label>)}<div className="actions"><button className="button" disabled={stale} onClick={()=>resolve(false)}>Это разные сделки</button><button className="button primary" disabled={stale} onClick={()=>resolve(true)}>Подтвердить объединение</button></div></>}
      </>}
      </>}{error&&<p className="form-error" role="alert">{error}</p>}</div>}{selected.resolution&&<div className="callout">✓ {selected.resolution.type} · {date(selected.resolution.at)}</div>}</>}
    {tab==='request'&&<RequestView key={selected.id} value={selected.request}/>}
    {tab==='data'&&<div className="comparison"><div><h3>До обработки</h3><Json value={selected.before}/></div><div><h3>После обработки</h3><Json value={selected.after}/></div></div>}
    {tab==='files'&&<><h3>Контакты после обработки</h3>{selected.after.map(d=><div className="candidate" key={d.id}><strong>Сделка #{d.id}</strong><span>{d.contacts.map(c=>`#${c.contact.id}${c.is_primary?' (основной)':''}`).join(' · ')}</span></div>)}<h3>Документы и сохранённые ссылки</h3>{[...new Set(selected.after.flatMap(d=>[...documents(d),...(d.document_refs||[])]))].map(id=>{const file=mock.initial_state.files.find(f=>f.id===id);return <div className="candidate" key={id}><strong>▤ {file?.name||'Файл'} <span className="mono">#{id}</span></strong><span>{file?.storage_key} · {file?.size.toLocaleString('ru-RU')} байт</span></div>;})}<p className="muted">Доступны только метаданные. Файлы не загружаются. Исходные ссылки видны во вкладке «До и после».</p></>}
    {tab==='audit'&&<><div className="candidate"><strong>Первичное решение: {outcomes[selected.outcome]}</strong><span>{selected.reason}</span></div>{run.actions.filter(x=>x.resultId===selected.id).map((x,i)=><div className="candidate" key={i}><strong>{x.type}</strong><span>{date(x.at)}</span><Json value={{choices:x.choices,versions:x.versions,before:x.before,after:x.after}}/></div>)}</>}
    </div></section></div>}
    {creating&&<CreateRequest contacts={mock.initial_state.contacts} onClose={()=>setCreating(false)} onSubmit={body=>{setCreating(false);execute([{scenario:'Заявка из формы',body}],'Заявка из формы');}}/>}
    {preview!==null&&<div className="overlay" onClick={()=>setPreview(null)}><section className="detail-modal" role="dialog" aria-modal="true" aria-label="Просмотр сценария" onClick={e=>e.stopPropagation()}><div className="panel-title"><div><div className="eyebrow">{catalog[preview].body.request_id}</div><h2>{catalog[preview].scenario}</h2><p>Предварительный просмотр. Данные не редактируются и не обрабатываются.</p></div><button autoFocus className="icon-button" aria-label="Закрыть" onClick={()=>setPreview(null)}>×</button></div><div className="detail-content"><p>{catalog[preview].help}</p>{catalog[preview].entries.map((entry,i)=><div key={`${preview}-${i}`}><h3>{entry.scenario}</h3><RequestView value={entry.body}/></div>)}</div><div className="modal-actions"><button className="button" onClick={()=>setPreview(null)}>Закрыть</button><button className="button primary" disabled={busy} onClick={()=>{const index=preview;setPreview(null);single(index);}}>▷ Запустить сценарий</button></div></section></div>}
  </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
