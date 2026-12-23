const outcomes = {
  CREATED: 'created', AUTO_MERGED: 'merged', REVIEW_REQUIRED: 'review',
  REPLAYED: 'repeated', ERROR: 'error',
};

export const pipelineNames = {
  1: 'Sales US', 2: 'Sales MENA', 3: 'Enrollment', 4: 'Duplicates', 5: 'Reactivation',
};

export const fileRoles = {
  signed_agreement: 'Договор', payment_proof: 'Подтверждение оплаты',
  birth_certificates: 'Документы ученика', academic_transcripts: 'Выписки об успеваемости',
};

export const conflictLabels = {
  'custom_fields.grade': 'Класс', 'custom_fields.children_enrolling': 'Количество детей',
  financial: 'Сумма и валюта', student_name: 'Имя ученика',
};

export function dealList(snapshot) {
  return Object.values(snapshot || {}).map(deal => ({ ...deal, id: deal.uid.value }));
}

export function studentLabel(deal) {
  if(deal.student_identity)return deal.student_identity.value || 'Имя не определено';
  const fields = deal.custom_fields || {};
  return fields.student_name || fields.student_legal_name || [fields.student_first_name, fields.student_last_name].filter(Boolean).join(' ') || 'Имя не указано';
}

export function identitySource(deal) {
  const identity=deal.student_identity;
  if(!identity)return '';
  const source={structured:'Структурированные поля',title:'Название сделки',comments:'Комментарий','title+comments':'Название и комментарий'}[identity.source];
  return [source,identity.conflict?'Противоречивое имя':null].filter(Boolean).join(' · ');
}

export function evidencePresentation(value) {
  const [kind,...parts]=value.split(':');
  const detail=parts.join(':');
  const labels={contact_id:'Контакт',PHONE:'Телефон',EMAIL:'Email',IM:'Мессенджер',payment:'Платёж',stage:'Стадия',student_name:'Сравнение имени',pipeline:'Воронка'};
  const names={MATCH:'совпадает',REVIEW:'неоднозначно',DIFFERENT:'различается',CONFLICT:'противоречие',independent:'независимая'};
  const tone=kind==='student_name'?{MATCH:'match',REVIEW:'warning',DIFFERENT:'different',CONFLICT:'warning'}[detail]||'neutral':kind==='pipeline'?'different':kind==='stage'?'neutral':kind==='IM'?'warning':'match';
  return {text:`${labels[kind]||kind}: ${names[detail]||detail}`,tone};
}

export function candidateLabel(item,id) {
  const role=item.candidateRoles?.[id];
  const outcome=item.outcome==='repeated'?(item.originalOutcome||item.outcome):item.outcome;
  if(role==='INCLUDED')return outcome==='merged'?(id===item.primaryId?'Основная сделка':'Объединена'):'Участник ручной проверки';
  const labels={HISTORICAL:'Историческая связь',DIFFERENT_STUDENT:'Другой ученик',INDEPENDENT_PIPELINE:'Независимая воронка',PENDING_REVIEW:'Осталась на отдельной проверке',INACTIVE:'Неактивная сделка',EXCLUDED:'Не включена в объединение'};
  if(role)return labels[role]||role;
  const evidence=item.evidence?.[id]||[];
  if(evidence.includes('student_name:DIFFERENT'))return labels.DIFFERENT_STUDENT;
  if(evidence.includes('pipeline:independent'))return labels.INDEPENDENT_PIPELINE;
  if(outcome==='merged'&&item.after.some(deal=>deal.id===id))return id===item.primaryId?'Основная сделка':'Объединена';
  return 'Найденный кандидат';
}

function reasonText(reason = '') {
  const translations = {
    'No matching student': 'Подходящего ученика не найдено',
    'No matching student; student name missing or ambiguous': 'Подходящего ученика не найдено; имя отсутствует или неоднозначно',
    'Historical matches only': 'Найдены только исторические сделки',
    'Ambiguous student identity': 'Личность ученика неоднозначна',
    'Completed sale requires review': 'Завершённая продажа требует проверки',
    'Stage cannot be selected automatically': 'Стадия не допускает автоматического выбора',
    'Incoming stage cannot be merged automatically': 'Стадия входящей заявки не допускает автообъединения',
    'Field conflict': 'Конфликт значений полей',
    'Primary deal is ambiguous': 'Неоднозначный выбор основной сделки',
    'Previously distinguished deals': 'Сделки раньше были признаны разными',
    'Independent sales pipelines require active Enrollment': 'Региональные продажи могут объединяться только с активной Enrollment',
    'Active Enrollment has priority': 'Приоритет активной Enrollment',
    'Existing active sales process has priority': 'Сохраняется действующий процесс продажи с учётом стадии и даты создания',
    'Only eligible active deal': 'Единственная допустимая активная сделка',
    'Request ID already used with a different body': 'ID запроса уже использован для другого тела',
    'Database transaction failed': 'Транзакция базы данных завершилась ошибкой',
  };
  if (reason.startsWith('Matching student and compatible active deals; ')) {
    return reason.replace('Matching student and compatible active deals; ', 'Совпадение ученика и совместимые активные сделки. ')
      .replace('Active Enrollment has priority', 'Приоритет активной Enrollment')
      .replace('Existing active sales process has priority', 'Сохранён существующий процесс продажи')
      .replace('selected stage', 'выбрана стадия').replace('and creation date', 'и дата создания');
  }
  return translations[reason] || reason;
}

export function parseItem(item) {
  const result = item.result || {};
  const before = dealList(result.before);
  const after = dealList(result.after);
  const candidateIds = result.candidate_ids || [];
  return {
    id: `${item.run_id}:${item.ordinal}`, ordinal: item.ordinal,
    scenario: item.scenario || 'Заявка', request: item.body,
    outcome: outcomes[item.outcome || result.outcome] || 'error',
    originalOutcome: outcomes[result.original_outcome],
    reason: reasonText(result.reason), originalReason: result.reason,
    incomingId: result.incoming_id, primaryId: result.primary_id, primaryReason: result.primary_reason?reasonText(result.primary_reason):null,
    matches: before.filter(deal => candidateIds.includes(deal.id)),
    candidateIds, evidence: result.evidence || {}, candidateRoles: result.candidate_roles || {}, before, after,
    reviewId: result.review_id, conflicts: result.conflicts || {},
    errorCode: result.error_code,
    startedAt:item.started_at,finishedAt:item.finished_at,
    duration: item.started_at && item.finished_at ? Math.max(0, new Date(item.finished_at) - new Date(item.started_at)) : null,
  };
}

export function parseRun(run, results = undefined) {
  let title = run.total_requests === 18 ? 'Все сценарии' : run.total_requests === 1 ? 'Одиночный запуск' : `Запуск · ${run.total_requests} заявок`;
  if (results?.length === 1) title = results[0].scenario;
  if (results?.length === 2 && results[1].outcome === 'repeated') title = results[1].scenario;
  return {
    id: run.uid, title, status: run.status, total: run.total_requests,
    processed: run.processed_requests, summary: run.summary || {},
    startedAt: run.started_at || run.created_at,
    duration: run.finished_at && run.started_at ? new Date(run.finished_at) - new Date(run.started_at) : null,
    results,
  };
}

export function withReview(result, comparison) {
  return {
    ...result, reviewStatus: comparison.status,
    resolution: comparison.resolution || result.resolution || null,
  };
}

export function defaultParticipants(comparison, primaryId) {
  const ids = dealList(comparison.deals).map(deal => deal.id);
  const incoming = comparison.incoming_id;
  if (ids.length <= 2) return ids;
  return [...new Set([incoming, primaryId].filter(id => ids.includes(id)))];
}

export function makeChoices(conflicts, selection) {
  return Object.fromEntries(Object.entries(conflicts).map(([field, options]) => {
    const index = selection[field];
    if (index === undefined || index === '' || !Object.hasOwn(options, Number(index))) {
      throw new Error('Выберите значения всех конфликтующих полей.');
    }
    return [field, options[Number(index)]];
  }));
}
