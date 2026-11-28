const KEY = 'wm_token'

export const auth = {
  get token() { return localStorage.getItem(KEY) },
  set(t) { t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY) },
}

let onUnauthorized = () => {}
export function setUnauthorizedHandler(fn) { onUnauthorized = fn }

export async function api(path, { method = 'GET', body, raw = false } = {}) {
  const headers = {}
  if (auth.token) headers.Authorization = `Bearer ${auth.token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined })
  if (res.status === 401 && path !== '/api/auth/login') {
    auth.set(null)
    onUnauthorized()
    throw new Error('Phiên đăng nhập đã hết hạn')
  }
  if (!res.ok) {
    let msg = `Lỗi ${res.status}`
    try { const j = await res.json(); msg = typeof j.detail === 'string' ? j.detail : msg } catch { /* ignore */ }
    throw new Error(msg)
  }
  return raw ? res : res.json()
}

export function qs(params) {
  const p = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => v !== undefined && v !== null && p.set(k, v))
  return p.toString()
}

export async function downloadFile(path, filename) {
  const res = await api(path, { raw: true })
  const blob = await res.blob()
  const url = window.URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename || 'Bao_cao.xlsx'
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => window.URL.revokeObjectURL(url), 2000)
}
