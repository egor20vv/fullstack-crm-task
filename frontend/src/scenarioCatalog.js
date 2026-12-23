import { sameDisplayValue } from './comparisonModel.js';

export function buildScenarioCatalog(requests) {
  return requests.map((entry, index) => {
    const previous = requests.slice(0, index).find(item =>
      item.body.request_id === entry.body.request_id && sameDisplayValue(item.body, entry.body));
    return { ...entry, entries: previous ? [previous, entry] : [entry] };
  });
}

export function scenarioLabel(item, catalog) {
  if (item.scenario) return item.scenario;
  const matches = catalog.filter(entry => sameDisplayValue(entry.body, item.body));
  const scenario = item.outcome === 'REPLAYED' ? matches.at(-1) : matches[0];
  return scenario?.scenario || item.body?.title || 'Заявка';
}
