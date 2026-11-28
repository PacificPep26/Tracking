// Server lưu UTC không kèm 'Z' -> thêm vào để trình duyệt hiểu đúng
export const parseUtc = (s) => (s ? new Date(/[zZ]|[+-]\d\d:\d\d$/.test(s) ? s : s + 'Z') : null)

export function fmtDur(sec) {
  sec = Math.round(sec || 0)
  const h = Math.floor(sec / 3600)
  const m = Math.floor((sec % 3600) / 60)
  if (h) return `${h}g ${String(m).padStart(2, '0')}p`
  if (m) return `${m}p`
  return `${sec}s`
}

export const fmtTime = (s) =>
  parseUtc(s)?.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }) ?? '—'

export const fmtDateTime = (s) =>
  parseUtc(s)?.toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' }) ?? '—'

export function timeAgo(s) {
  const d = parseUtc(s)
  if (!d) return 'chưa kết nối'
  const sec = (Date.now() - d.getTime()) / 1000
  if (sec < 90) return 'vừa xong'
  if (sec < 3600) return `${Math.round(sec / 60)} phút trước`
  if (sec < 86400) return `${Math.round(sec / 3600)} giờ trước`
  return `${Math.round(sec / 86400)} ngày trước`
}

export const CAT = {
  productive: { label: 'Năng suất', color: 'var(--c-prod)' },
  unproductive: { label: 'Không năng suất', color: 'var(--c-unprod)' },
  neutral: { label: 'Trung tính', color: 'var(--c-neutral)' },
  idle: { label: 'Rảnh', color: 'var(--c-idle)' },
}

export const PRESETS = [
  { id: 'today', label: 'Hôm nay' },
  { id: 'yesterday', label: 'Hôm qua' },
  { id: '7d', label: '7 ngày' },
  { id: '30d', label: '30 ngày' },
]

export function presetRange(id) {
  const start = new Date(); start.setHours(0, 0, 0, 0)
  let end = new Date()
  if (id === 'yesterday') { end = new Date(start); start.setDate(start.getDate() - 1) }
  if (id === '7d') start.setDate(start.getDate() - 6)
  if (id === '30d') start.setDate(start.getDate() - 29)
  return { start: start.toISOString(), end: end.toISOString() }
}

export const tzOffset = () => -new Date().getTimezoneOffset()
