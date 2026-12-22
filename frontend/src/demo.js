export const outcomes = { created: 'Новая сделка', merged: 'Объединено', review: 'Нужна проверка', repeated: 'Повтор', error: 'Ошибка' };
export const clone = value => structuredClone(value);
const phone = value => value.replace(/[^\d+]/g, '');
const name = value => (value || '').toLowerCase().trim().split(/\s+/).sort().join(' ');
const nearName = (left, right) => {
  const a = name(left), b = name(right);
  if (!a || !b) return false;
  let row = Array.from({ length:b.length + 1 }, (_, i) => i);
  for (let i=1;i<=a.length;i++) {
    const next=[i];
    for (let j=1;j<=b.length;j++) next[j]=Math.min(next[j-1]+1,row[j]+1,row[j-1]+Number(a[i-1]!==b[j-1]));
    row=next;
  }
  return row[b.length] <= 1;
};
const comms = contact => [...(contact.phones || []).map(x => `p:${phone(x.value)}`), ...(contact.emails || []).map(x => `e:${x.value.trim().toLowerCase()}`)];
export function createState(initial) { return { ...clone(initial), deals: initial.deals.map(d=>({...clone(d),version:1})), seen: {}, nextId: Math.max(...initial.deals.map(x => x.id)) + 1 }; }
function materialize(body, state) {
  const deal = { ...clone(body), id: state.nextId++, version:1 };
  delete deal.request_id;
  deal.contacts = body.contacts.map(link => {
    if (link.contact.id) return clone(link);
    const values = comms(link.contact);
    let contact = state.contacts.find(x => comms(x).some(v => values.includes(v)));
    if (!contact) { contact = { ...clone(link.contact), id: Math.max(0, ...state.contacts.map(x => x.id)) + 1 }; state.contacts.push(contact); }
    return { ...clone(link), contact: { id: contact.id } };
  });
  return deal;
}
export function processRequest(entry, state) {
  const start = performance.now();
  const body = entry.body;
  const result = { id: crypto.randomUUID(), scenario: entry.scenario || 'Собственный запрос', request: clone(body), matches: [], before: [], after: [], evidence: [], conflicts: [], primaryId: null };
  const finish = (outcome, reason) => ({ ...result, outcome, reason, duration: Math.max(1, Math.round(performance.now() - start)) });
  if (!body || typeof body !== 'object' || Array.isArray(body) || typeof body.request_id !== 'string' || !body.request_id.trim()) return finish('error', 'Нужен объект с непустым request_id.');
  if (state.seen[body.request_id]) { result.primaryId = state.seen[body.request_id].primaryId; return finish('repeated', 'Этот request_id уже обработан в текущем запуске.'); }
  if (!body.title || ![1,2,3,4,5].includes(body.category_id) || !body.stage_id || !Array.isArray(body.contacts) || !body.contacts.length || body.contacts.filter(x => x.is_primary === true).length !== 1 || !body.custom_fields || typeof body.custom_fields !== 'object' || Array.isArray(body.custom_fields)) return finish('error', 'Проверьте title, category_id, stage_id, custom_fields и ровно один основной контакт.');
  if (body.contacts.some(x => !x.contact || (x.contact.id ? !state.contacts.some(c => c.id === x.contact.id) : !comms(x.contact).length && !x.contact.first_name && !x.contact.last_name))) return finish('error', 'Контакт не существует или не содержит имени либо способа связи.');
  const incomingValues = body.contacts.flatMap(x => x.contact.id ? comms(state.contacts.find(c => c.id === x.contact.id)) : comms(x.contact));
  const ids = body.contacts.map(x => x.contact.id).filter(Boolean);
  const cf = body.custom_fields;
  const student = cf.student_name || (body.title.startsWith('Student: ') ? body.title.slice(9) : body.comments?.startsWith('Student name: ') ? body.comments.slice(14) : '');
  const candidates = state.deals.filter(d => {
    if(d.merged_into_id) return false;
    const contactMatch = d.contacts.some(x => ids.includes(x.contact.id) || comms(state.contacts.find(c => c.id === x.contact.id)).some(v => incomingValues.includes(v)));
    const paymentMatch = ['payment_enrollment_id', 'payment_tuition_id'].some(k => cf[k] && cf[k] === d.custom_fields[k]);
    return contactMatch || paymentMatch;
  });
  result.matches = clone(candidates);
  result.before = clone(candidates);
  if (candidates.length) result.evidence.push('Совпал связанный контакт, нормализованный телефон, email или ID платежа.');
  const eligible = candidates.filter(d => ![4,5].includes(d.category_id) && !['LOST','WON','DUPLICATE'].includes(d.stage_id) && (d.category_id === body.category_id || d.category_id === 3));
  const exact = eligible.filter(d => student && name(student) === name(d.custom_fields.student_name));
  exact.sort((a,b) => Number(b.category_id === 3) - Number(a.category_id === 3) || a.created_at.localeCompare(b.created_at) || a.id-b.id);
  const primary = exact[0];
  const incoming = materialize(body, state);
  state.deals.push(incoming);
  result.incomingId = incoming.id;
  result.primaryId = primary?.id || incoming.id;
  let output;
  if (primary) {
    result.evidence.push('Имя ученика совпало после нормализации порядка слов и регистра.');
    result.selection = primary.category_id === 3 ? 'Приоритет активной сделки зачисления.' : 'Активная сделка той же воронки; затем дата создания и ID по возрастанию. Менеджер сохраняется.';
    result.conflicts = ['grade', 'opportunity'].filter(k => { const a = k === 'grade' ? primary.custom_fields[k] : primary[k]; const b = k === 'grade' ? cf[k] : body[k]; return a !== undefined && b !== undefined && a !== b; });
    if (result.conflicts.length) output = finish('review', 'Ученик совпал, но класс или сумма различаются. Сохранены обе сделки для проверки.');
    else {
      // Деморежим: не заменяет полноценные транзакции и правила будущего API.
      primary.custom_fields = { ...clone(cf), ...primary.custom_fields };
      primary.document_refs = [...new Set([...(primary.document_refs || []), ...documents(primary), ...documents(incoming)])];
      for (const link of incoming.contacts) if (!primary.contacts.some(x => x.contact.id === link.contact.id)) primary.contacts.push({ ...clone(link), is_primary: false, sort: primary.contacts.length });
      incoming.merged_into_id = primary.id; incoming.stage_id = 'DUPLICATE';
      primary.version++; incoming.version++;
      output = finish('merged', 'Совпали ученик и контакт; явных конфликтов класса и суммы нет. Применено предварительное демоправило.');
    }
  } else if (eligible.length && (!student || eligible.some(d => nearName(d.custom_fields.student_name, student))) || candidates.some(d => ['payment_enrollment_id','payment_tuition_id'].some(k => cf[k] && cf[k] === d.custom_fields[k]))) {
    output = finish('review', 'Есть связь с существующей сделкой, но личность ученика не подтверждена однозначно. Обе сделки сохранены.');
  } else output = finish('created', candidates.length ? 'Совпадение контакта не даёт подходящей основной сделки: другой ученик, регион или неактивная воронка/стадия.' : 'Связанных сделок не найдено. Создана самостоятельная сделка.');
  output.after = clone(state.deals.filter(d => d.id === incoming.id || candidates.some(c => c.id === d.id)));
  state.seen[body.request_id] = { primaryId: output.primaryId };
  return output;
}
export function documents(deal) { return ['signed_agreement','payment_proof','birth_certificates','academic_transcripts'].flatMap(k => { const v = deal.custom_fields[k]; return Array.isArray(v) ? v : v ? [v] : []; }); }
