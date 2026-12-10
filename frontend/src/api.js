const BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '')

async function req(method, path, body) {
  const r = await fetch(BASE + path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!r.ok) {
    let msg = r.statusText
    try { msg = (await r.json()).detail || msg } catch (e) { /* ignore */ }
    throw new Error(msg)
  }
  return r.json()
}

export const api = {
  health: () => req('GET', '/api/health'),
  home: () => req('GET', '/api/home'),
  search: (body) => req('POST', '/api/search', body),
  recommend: (q, filters) => req('POST', '/api/recommend', { q, filters }),
  product: (id) => req('GET', `/api/products/${encodeURIComponent(id)}`),
  deal: (id, params) => req('GET', `/api/products/${encodeURIComponent(id)}/deal?` + new URLSearchParams(params)),
  ask: (id, question) => req('POST', `/api/products/${encodeURIComponent(id)}/ask`, { question }),
  compare: (ids) => req('POST', '/api/compare', { ids }),
}

export const money = (v) => (v === null || v === undefined ? '—' : '¥' + Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 2 }))
