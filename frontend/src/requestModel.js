import Ajv2020 from 'ajv/dist/2020.js';
import addFormats from 'ajv-formats';

const ajv = new Ajv2020({ allErrors: true, strict: false, multipleOfPrecision: 10 });
addFormats(ajv);
const validators = new WeakMap();
const defaultStages = ['NEW','CONTACTED','IN_PROGRESS','DEMO_SCHEDULED','PAYMENT_PENDING','WON','LOST','DUPLICATE'];

export function validateRequest(body, schema, referenceData) {
  let validate = validators.get(schema);
  if (!validate) {
    validate = ajv.compile(schema);
    validators.set(schema, validate);
  }
  validate(body);
  const errors = (validate.errors || []).map(error => {
    const path = error.instancePath || 'Заявка';
    const messages = {
      required: `обязательное поле ${error.params.missingProperty}`,
      additionalProperties: `неизвестное поле ${error.params.additionalProperty}`,
      type: 'неверный тип', enum: 'недопустимое значение', format: 'неверный формат',
      pattern: 'неверный формат', minLength: 'пустое значение', anyOf: 'недопустимая форма или тип',
      contains: 'должен быть ровно один основной контакт', uniqueItems: 'повторяющиеся элементы',
      minimum: 'значение ниже минимума', maximum: 'значение выше максимума',
      multipleOf: 'недопустимая точность', minItems: 'недостаточно элементов',
    };
    return `${path}: ${messages[error.keyword] || error.message}`;
  });
  if (!body || typeof body !== 'object' || Array.isArray(body)) return errors;
  if (typeof body.opportunity === 'number' && Number(body.opportunity.toFixed(2)) !== body.opportunity) errors.push('opportunity: допустимо до двух десятичных знаков');
  if (typeof body.stage_id === 'string' && !(referenceData?.stages || defaultStages).includes(body.stage_id)) errors.push('stage_id: недопустимое значение');
  if (typeof body.currency_id === 'string' && referenceData?.currencies && !referenceData.currencies.includes(body.currency_id)) errors.push('currency_id: недопустимое значение');
  if (Array.isArray(body.contacts)) {
    const ids = body.contacts.map(link => link?.contact?.id).filter(id => id !== undefined);
    if (new Set(ids).size !== ids.length) errors.push('Контакт нельзя связать со сделкой дважды');
    for (const [index, link] of body.contacts.entries()) {
      const contact = link?.contact;
      if (contact && typeof contact === 'object' && Object.hasOwn(contact, 'id') && Object.keys(contact).length !== 1) errors.push(`Контакт ${index + 1}: ссылка на существующий контакт должна содержать только id`);
    }
  }
  return errors;
}

export function normalizeForm(value){
  const next=JSON.parse(JSON.stringify(value));
  for(const key of ['birth_certificates','academic_transcripts']){
    const v=next.custom_fields?.[key];
    if(typeof v==='string'&&/^[1-9]\d*(,\s*[1-9]\d*)*$/.test(v))next.custom_fields[key]=[...new Set(v.split(',').map(Number))];
  }
  return next;
}
export function parseDraft(text,validate){
  try{const value=JSON.parse(text);const errors=validate(value);return {value,errors};}
  catch{return {errors:['Некорректный JSON: проверьте кавычки, запятые и скобки.']};}
}
