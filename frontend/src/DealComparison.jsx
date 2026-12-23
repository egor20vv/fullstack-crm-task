import React, { useState } from 'react';
import { comparisonRows, displayComparisonValue } from './comparisonModel';
import { identitySource, studentLabel } from './serverModel';

export function DealComparison({deals,metadata={},conflicts={},choices={},onChoice,disabled=false,participants=[],primaryId,columnTitles}) {
  const [showAll,setShowAll]=useState(false);
  const rows=comparisonRows(deals,metadata,conflicts);
  const visible=showAll?rows:rows.filter(row=>row.different||row.conflict||row.kind==='contact'||row.kind==='file'||row.kind==='payment');
  const selecting=Boolean(onChoice&&Object.keys(conflicts).length);
  if(!deals.length)return <p>Нет данных для сравнения.</p>;
  return <section className="field-comparison">
    <div className="comparison-toolbar"><h3>Сравнение полей и связей</h3><button type="button" className={`chip ${showAll?'chosen':''}`} onClick={()=>setShowAll(!showAll)}>{showAll?'Показать различия':'Показать все поля'}</button></div>
    <p>Выделены различающиеся значения. Поля, требующие выбора, отмечены отдельно.</p>
    <div className="comparison-scroll"><table className="comparison-table"><thead><tr><th>Поле</th>{deals.map((deal,index)=><th key={`${deal?.id}:${index}`} className={participants.length&&!participants.includes(deal?.id)?'excluded-column':''}>{columnTitles?.[index]||`#${deal?.id} · ${deal?studentLabel(deal):'—'}`}<small>{deal?.id===primaryId?'Основная сделка':deal?identitySource(deal):''}</small></th>)}{selecting&&<th>Сохранить</th>}</tr></thead><tbody>
    {visible.map(row=><tr key={row.key} className={row.conflict?'conflict-row':row.different?'difference-row':''}><th scope="row">{row.label}{row.conflict&&<small>Требуется выбор</small>}{row.description&&<small>{row.description}</small>}</th>{row.values.map((value,index)=><td key={index} className={participants.length&&!participants.includes(deals[index]?.id)?'excluded-column':''}>{displayComparisonValue(value,row.kind)}</td>)}{selecting&&<td>{row.conflict?<select aria-label={`Сохранить ${row.label}`} value={choices[row.key]??''} disabled={disabled} onChange={event=>onChoice(row.key,event.target.value)}><option value="">Выберите значение</option>{conflicts[row.key].map((value,index)=><option key={index} value={index}>{value===null||(row.key==='financial'&&value?.opportunity===null&&value?.currency_id===null)?'Очистить значение':displayComparisonValue(value,row.kind)}</option>)}</select>:<span className="muted">—</span>}</td>}</tr>)}
    </tbody></table>{!visible.length&&<p>Различий нет. Можно открыть все поля.</p>}</div>
  </section>;
}

export function SnapshotChanges({before,after}) {
  const previous=new Map(before.map(deal=>[deal.id,deal]));
  const untouched=before.filter(deal=>!after.some(item=>item.id===deal.id));
  return <>{after.map(deal=><section key={deal.id} className="snapshot-change"><h3>Сделка #{deal.id} · {studentLabel(deal)}</h3><DealComparison deals={[previous.get(deal.id),deal]} columnTitles={['До обработки','После обработки']}/></section>)}{untouched.length>0&&<p>Без изменений: {untouched.map(deal=>`#${deal.id}`).join(', ')}.</p>}<details><summary>Исходные снимки JSON</summary><div className="comparison"><div><h3>До</h3><pre>{JSON.stringify(before,null,2)}</pre></div><div><h3>После</h3><pre>{JSON.stringify(after,null,2)}</pre></div></div></details></>;
}
