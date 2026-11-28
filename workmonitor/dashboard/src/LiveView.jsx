import { useEffect, useRef, useState } from 'react'
import { api } from './api'

/** Xem màn hình trực tiếp của 1 nhân viên (~1 hình/giây).
 *  inline: hiện sẵn trong trang (không có nút Đóng); "Phóng to" mới mở dạng cửa sổ toàn màn hình. */
export default function LiveView({ emp, onClose, inline = false }) {
  const [paused, setPaused] = useState(false)
  const [full, setFull] = useState(false)
  const { url, age, status, err } = useLiveFrame(emp.id, { paused })

  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && (inline ? setFull(false) : onClose())
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  }, [inline, onClose])

  function snapshot() {
    if (!url) return
    const a = document.createElement('a')
    a.href = url
    a.download = `${emp.display_name}_${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.jpg`
    a.click()
  }

  const badge = {
    connecting: ['Đang kết nối…', 'connecting'],
    live: ['TRỰC TIẾP', 'live'],
    stale: ['Mất tín hiệu', 'stale'],
    error: ['Lỗi', 'stale'],
  }[paused ? 'stale' : status]

  const card = (
      <div className={`card live-modal ${full ? 'full' : inline ? 'inline' : ''}`} onClick={(e) => e.stopPropagation()}>
        <div className="row">
          <span className={`live-badge ${paused ? 'stale' : badge[1]}`}>{paused ? 'Tạm dừng' : badge[0]}</span>
          <div>
            <div className="strong">{emp.display_name}</div>
            <div className="muted small">
              {emp.hostname} · {age != null && !paused ? `trễ ${age.toFixed(1)}s` : '—'} · nhân viên được thông báo khi đang bị xem
            </div>
          </div>
          <div className="spacer" />
          <button className="ghost" onClick={() => setPaused(!paused)}>{paused ? 'Tiếp tục' : 'Tạm dừng'}</button>
          <button className="ghost" onClick={snapshot} disabled={!url}>Lưu ảnh</button>
          <button className="ghost" onClick={() => setFull(!full)}>{full ? 'Thu nhỏ' : 'Phóng to'}</button>
          {!inline && <button className="ghost" onClick={onClose}>Đóng</button>}
        </div>
        {err && <div className="muted small">{err}</div>}
        <div className="live-screen">
          {url ? <img src={url} alt="Màn hình trực tiếp" /> : (
            <div className="live-wait">
              <div className="spinner" />
              Đang chờ agent gửi hình (tối đa ~3 giây)…
            </div>
          )}
        </div>
      </div>
  )
  if (inline && !full) return card
  return <div className="modal-bg" onClick={inline ? () => setFull(false) : onClose}>{card}</div>
}

/** Mở phiên xem trực tiếp và lấy khung hình mới nhất mỗi `intervalMs`; đóng phiên khi unmount/tạm dừng. */
export function useLiveFrame(empId, { paused = false, intervalMs = 1000 } = {}) {
  const [url, setUrl] = useState(null)
  const [age, setAge] = useState(null)
  const [status, setStatus] = useState('connecting') // connecting | live | stale | error
  const [err, setErr] = useState('')
  const lastUrl = useRef(null)

  useEffect(() => {
    if (paused) return
    let alive = true
    let timer
    let sinceFrame = Date.now()
    api(`/api/live/${empId}/start`, { method: 'POST' })
      .then((r) => !r.online && setErr('Agent đang ngoại tuyến — sẽ hiện hình ngay khi máy kết nối lại.'))
      .catch((e) => { setErr(e.message); setStatus('error') })

    async function poll() {
      try {
        const res = await api(`/api/live/${empId}/frame`, { raw: true })
        if (!alive) return
        if (res.status === 200) {
          const blob = await res.blob()
          if (!alive) return
          const u = URL.createObjectURL(blob)
          if (lastUrl.current) URL.revokeObjectURL(lastUrl.current)
          lastUrl.current = u
          setUrl(u)
          const a = parseFloat(res.headers.get('X-Frame-Age') || '0')
          setAge(a)
          sinceFrame = Date.now()
          setStatus(a > 5 ? 'stale' : 'live')
        } else if (Date.now() - sinceFrame > 8000) {
          setStatus(lastUrl.current ? 'stale' : 'connecting')
        }
      } catch (e) { alive && setErr(e.message) }
      if (alive) timer = setTimeout(poll, intervalMs)
    }
    poll()

    return () => {
      alive = false
      clearTimeout(timer)
      api(`/api/live/${empId}/stop`, { method: 'POST' }).catch(() => {})
    }
  }, [empId, paused, intervalMs])

  useEffect(() => () => lastUrl.current && URL.revokeObjectURL(lastUrl.current), [])
  return { url, age, status, err }
}
