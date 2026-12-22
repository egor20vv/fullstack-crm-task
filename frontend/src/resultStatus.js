import { outcomes } from './demo.js';
// Current UI state is separate from the immutable initial system verdict.
export const displayOutcomes={...outcomes,manual_merged:'Объединено вручную',distinct:'Разные сделки'};
export function displayStatus(result){
  if(result.outcome!=='review'||!result.resolution)return result.outcome;
  return result.resolution.type==='Подтверждено объединение'?'manual_merged':'distinct';
}
