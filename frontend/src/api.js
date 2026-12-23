const PAGE_SIZE = 100;

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : detail?.code || `HTTP ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

async function request(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: options.body ? { 'Content-Type': 'application/json' } : undefined,
  });
  const contentType = response.headers.get('content-type') || '';
  if (!contentType.includes('application/json')) {
    throw new ApiError(response.status, 'API недоступен или вернул неожиданный ответ.');
  }
  const value = await response.json();
  if (!response.ok) throw new ApiError(response.status, value.detail || value.cause || value.message);
  return value;
}

export const api = {
  referenceData: () => request('/crm/reference-data'),
  listRuns: (before = null) => request(`/runs?limit=${PAGE_SIZE}${before ? `&before=${encodeURIComponent(before)}` : ''}`),
  getRun: id => request(`/runs/${id}`),
  startRun: payload => request('/runs?wait=false', { method: 'POST', body: JSON.stringify(payload) }),
  dealDetails: (runId, dealId) => request(`/runs/${runId}/deals/${dealId}/details`),
  async listItems(runId, after = undefined) {
    const items = [];
    while (true) {
      const page = await request(`/runs/${runId}/items?limit=${PAGE_SIZE}${after === undefined ? '' : `&after_ordinal=${after}`}`);
      items.push(...page);
      if (page.length < PAGE_SIZE) return items;
      after = page.at(-1).ordinal;
    }
  },
  comparison(runId, reviewId, participants = undefined) {
    const query = new URLSearchParams();
    participants?.forEach(id => query.append('participant_ids', String(id)));
    return request(`/runs/${runId}/reviews/${reviewId}/comparison${query.size ? `?${query}` : ''}`);
  },
  resolveReview: (runId, reviewId, payload) => request(`/runs/${runId}/reviews/${reviewId}/resolve`, { method: 'POST', body: JSON.stringify(payload) }),
};

export const pageSize = PAGE_SIZE;
