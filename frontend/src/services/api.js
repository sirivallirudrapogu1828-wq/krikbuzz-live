import axios from 'axios'

export const API_BASE_URL = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('krikbuzz_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

export function buildWsUrl(matchId = 'demo', since = 0) {
  const params = new URLSearchParams({ matchId, since: String(since) })
  const configuredWs = import.meta.env.VITE_WS_URL
  if (configuredWs) {
    return `${configuredWs.replace(/\/$/, '')}/ws?${params.toString()}`
  }
  if (API_BASE_URL) {
    const wsBase = API_BASE_URL.replace(/^http/i, (m) => (m.toLowerCase() === 'https' ? 'wss' : 'ws'))
    return `${wsBase}/ws?${params.toString()}`
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${window.location.host}/ws?${params.toString()}`
}

export function extractErrorMessage(err, fallback = 'Something went wrong. Please try again.') {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((d) => d.msg || String(d)).join(', ')
  }
  return err?.message || fallback
}

// Structured API helpers
export const authApi = {
  signup: (data) => api.post('/api/auth/signup', data).then((r) => r.data),
  login: (data) => api.post('/api/auth/login', data).then((r) => r.data),
  me: () => api.get('/api/auth/me').then((r) => r.data),
}

export const matchApi = {
  health: () => api.get('/api/health').then((r) => r.data),
  list: () => api.get('/api/matches').then((r) => r.data),
  get: (id = 'demo') => api.get(`/api/matches/${id}`).then((r) => r.data),
  balls: (id = 'demo', since = 0) =>
    api.get(`/api/matches/${id}/balls`, { params: { since } }).then((r) => r.data),
  summary: (id = 'demo') => api.get(`/api/matches/${id}/summary`).then((r) => r.data),
  simulate: (id = 'demo', payload = { action: 'step', count: 1 }) =>
    api.post(`/api/matches/${id}/simulate`, payload).then((r) => r.data),
}

export const predictionApi = {
  submit: (id = 'demo', payload) =>
    api.post(`/api/matches/${id}/predictions`, payload).then((r) => r.data),
  mine: (id = 'demo') => api.get(`/api/matches/${id}/predictions`).then((r) => r.data),
  leaderboard: (id = 'demo') => api.get(`/api/matches/${id}/leaderboard`).then((r) => r.data),
}

export const chatApi = {
  list: (id = 'demo', limit = 60) =>
    api.get(`/api/matches/${id}/chat`, { params: { limit } }).then((r) => r.data),
  send: (id = 'demo', text) => api.post(`/api/matches/${id}/chat`, { text }).then((r) => r.data),
}

export const aiApi = {
  ask: (id = 'demo', question) =>
    api.post(`/api/matches/${id}/ask`, { question }).then((r) => r.data),
}

export const adminApi = {
  overview: () => api.get('/api/admin/overview').then((r) => r.data),
  users: () => api.get('/api/admin/users').then((r) => r.data),
  chat: () => api.get('/api/admin/chat').then((r) => r.data),
  predictions: () => api.get('/api/admin/predictions').then((r) => r.data),
  health: () => api.get('/api/admin/health').then((r) => r.data),
}
