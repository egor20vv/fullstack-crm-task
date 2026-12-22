import { clone, documents } from './demo.js';
export function currentDeal(state,id) {
  const seen=new Set();
  let deal=state.deals.find(d=>d.id===Number(id));
  while(deal?.merged_into_id){
    if(seen.has(deal.id)) throw new Error('Циклическая связь объединения');
    seen.add(deal.id);deal=state.deals.find(d=>d.id===deal.merged_into_id);
  }
  return deal;
}
export const fieldValue=(deal,key)=>key==='grade'?deal?.custom_fields?.grade:deal?.[key];
export function comparison(state,result,targetId) {
  const donor=currentDeal(state,result.incomingId);
  const target=currentDeal(state,targetId || (result.primaryId!==result.incomingId?result.primaryId:result.matches[0]?.id));
  if(!donor||!target) return null;
  return { target:clone(target),donor:clone(donor), versions:{[target.id]:target.version,[donor.id]:donor.version}, conflicts:['grade','opportunity'].filter(k=>fieldValue(target,k)!==undefined&&fieldValue(donor,k)!==undefined&&fieldValue(target,k)!==fieldValue(donor,k)), alreadyMerged:target.id===donor.id };
}
export function isStale(state,snapshot) {
  return !snapshot || Object.entries(snapshot.versions).some(([id,version])=>{const d=state.deals.find(x=>x.id===Number(id));return !d||d.version!==version||!!d.merged_into_id;});
}
export function resolveReview(state,result,snapshot,choices,merge) {
  if(result.resolution) return {status:'resolved'};
  if(isStale(state,snapshot)) return {status:'stale',comparison:comparison(state,result,snapshot?.target.id)};
  if(snapshot.alreadyMerged) return {status:'alreadyMerged'};
  if(merge&&snapshot.conflicts.some(k=>!['existing','incoming'].includes(choices[k]))) return {status:'invalid'};
  const next=clone(state);
  const target=next.deals.find(d=>d.id===snapshot.target.id);
  const donor=next.deals.find(d=>d.id===snapshot.donor.id);
  const before=clone([target,donor]);
  if(merge){
    target.document_refs=[...new Set([...(target.document_refs||[]),...(donor.document_refs||[]),...documents(target),...documents(donor)])];
    for(const [key,value] of Object.entries(donor.custom_fields)){
      if(Array.isArray(value)) target.custom_fields[key]=[...new Set([...(Array.isArray(target.custom_fields[key])?target.custom_fields[key]:[]),...value])];
      else if(!Object.prototype.hasOwnProperty.call(target.custom_fields,key)) target.custom_fields[key]=clone(value);
    }
    for(const key of snapshot.conflicts){if(choices[key]==='incoming'){if(key==='grade')target.custom_fields.grade=donor.custom_fields.grade;else target[key]=donor[key];}}
    if(target.opportunity===undefined&&donor.opportunity!==undefined)target.opportunity=donor.opportunity;
    if(target.currency_id===undefined&&donor.currency_id!==undefined)target.currency_id=donor.currency_id;
    for(const link of donor.contacts) if(!target.contacts.some(x=>x.contact.id===link.contact.id)) target.contacts.push({...clone(link),is_primary:false,sort:target.contacts.length});
    if(donor.comments&&donor.comments!==target.comments)target.comments=[target.comments,donor.comments].filter(Boolean).join('\n');
    donor.merged_into_id=target.id;donor.stage_id='DUPLICATE';
    target.version++;donor.version++;
  }
  return {status:'ok',state:next,action:{resultId:result.id,at:new Date().toISOString(),type:merge?'Подтверждено объединение':'Сделки признаны разными',choices:clone(choices),versions:clone(snapshot.versions),before,after:clone([target,donor])}};
}
