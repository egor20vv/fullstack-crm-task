export const outcomes = {
  created: 'Новая сделка', merged: 'Автообъединение', review: 'Нужна проверка',
  repeated: 'Повтор', error: 'Ошибка',
};

export const displayOutcomes = {
  ...outcomes, manual_merged: 'Объединено вручную', distinct: 'Разные сделки', resolved: 'Проверка закрыта',
};

// Current manual decision is separate from the server's original verdict.
export function displayStatus(result) {
  if (result.outcome !== 'review') return result.outcome;
  if (result.resolution?.action === 'merge') return 'manual_merged';
  if (result.resolution?.action === 'distinct') return 'distinct';
  return result.reviewStatus === 'RESOLVED' ? 'resolved' : 'review';
}
