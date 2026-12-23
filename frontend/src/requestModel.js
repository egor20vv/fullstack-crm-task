// Validator for the JSON Schema keywords used by the supplied fixtures.
export const defaultCurrencies=['USD','EUR','GBP','AED','SAR'];

export function validateRequest(body,dealSchema,contactSchema,referenceData){
  const errors=[];
  const contactContract=structuredClone(contactSchema);
  for(const key of ['phones','emails','im']){
    contactContract.properties[key].items.properties.provider={type:['string','null']};
    if(key!=='phones')contactContract.properties[key].items.properties.value_type.enum=['HOME','WORK','OTHER'];
  }
  const dealContract=structuredClone(dealSchema);
  dealContract.properties.stage_id.enum=referenceData?.stages||dealSchema.properties.stage_id.enum;
  dealContract.properties.currency_id.enum=referenceData?.currencies||defaultCurrencies;
  const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
  function check(value,schema,path,output){
    if(schema.$ref){check(value,contactContract,path,output);return;}
    const types=Array.isArray(schema.type)?schema.type:schema.type?[schema.type]:[];
    if(types.length&&!types.some(t=>t==='null'?value===null:t==='object'?object(value):t==='array'?Array.isArray(value):t==='integer'?Number.isInteger(value):t==='number'?typeof value==='number'&&Number.isFinite(value):typeof value===t)){output.push(`${path}: неверный тип`);return;}
    if(schema.enum&&!schema.enum.includes(value))output.push(`${path}: недопустимое значение`);
    if(typeof value==='string'){
      if(schema.minLength&&value.length<schema.minLength)output.push(`${path}: пустое значение`);
      if(schema.pattern&&!new RegExp(schema.pattern).test(value))output.push(`${path}: неверный формат`);
      if(/\.(created_at|updated_at|birthdate)$/.test(path)&&!validDate(value))output.push(`${path}: недопустимая дата`);
    }
    if(typeof value==='number'&&schema.minimum!==undefined&&value<schema.minimum)output.push(`${path}: минимум ${schema.minimum}`);
    if(object(value)){
      for(const key of schema.required||[])if(!Object.hasOwn(value,key))output.push(`${path}.${key}: обязательное поле`);
      for(const [key,v]of Object.entries(value)){
        if(schema.properties?.[key])check(v,schema.properties[key],`${path}.${key}`,output);
        else if(schema.additionalProperties===false)output.push(`${path}.${key}: неизвестное поле`);
      }
    }
    if(Array.isArray(value)){
      if(schema.minItems&&value.length<schema.minItems)output.push(`${path}: недостаточно элементов`);
      if(schema.uniqueItems&&new Set(value.map(x=>JSON.stringify(x))).size!==value.length)output.push(`${path}: повторяющиеся элементы`);
      if(schema.items)value.forEach((v,i)=>check(v,schema.items,`${path}[${i}]`,output));
    }
    if(schema.anyOf&&!schema.anyOf.some(s=>{const branch=[];check(value,s,path,branch);return !branch.length;}))output.push(`${path}: нужны ID, имя или способы связи`);
  }
  if(!object(body))return ['Тело заявки должно быть объектом'];
  if(typeof body.request_id!=='string'||!body.request_id.trim())errors.push('request_id: обязательная непустая строка');
  const {request_id,...deal}=body;
  check(deal,{...dealContract,required:dealSchema.required.filter(key=>key!=='created_at')},'Заявка',errors);
  if(typeof body.opportunity==='number'&&(body.opportunity>=1e12||Number(body.opportunity.toFixed(2))!==body.opportunity))errors.push('opportunity: допустимо до 12 цифр до запятой и 2 после');
  if(Object.hasOwn(deal,'id'))errors.push('id: идентификатор сделки назначает сервер');
  if(Array.isArray(body.contacts)){
    if(body.contacts.filter(x=>x?.is_primary===true).length!==1)errors.push('Должен быть ровно один основной контакт');
    const ids=body.contacts.map(link=>link?.contact?.id).filter(id=>id!==undefined);
    if(new Set(ids).size!==ids.length)errors.push('Контакт нельзя связать со сделкой дважды');
    body.contacts.forEach((link,i)=>{
      const c=link?.contact;
      if(object(c)&&Object.hasOwn(c,'id')&&Object.keys(c).length!==1)errors.push(`Контакт ${i+1}: ссылка на существующий контакт должна содержать только id`);
    });
  }
  return errors;
}
function validDate(value){
  const match=/^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}):(\d{2})(Z|[+-](\d{2}):(\d{2})))?$/.exec(value);
  if(!match)return false;
  const [,y,m,d,h,minutes,seconds,,offsetHours,offsetMinutes]=match;
  const year=Number(y),month=Number(m),day=Number(d);
  const date=new Date(0);date.setUTCFullYear(year,month-1,day);
  return year>0&&date.getUTCFullYear()===year&&date.getUTCMonth()===month-1&&date.getUTCDate()===day&&
    (h===undefined||(Number(h)<24&&Number(minutes)<60&&Number(seconds)<60&&Number(offsetHours||0)<24&&Number(offsetMinutes||0)<60));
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
