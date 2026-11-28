import { useCallback, useEffect, useState } from 'react'
import { CAT, fmtDur, parseUtc } from './util'

export function useAsync(fn, deps) {
  const [state, set] = useState({ data: null, error: null, loading: true })
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let live = true
    set((s) => ({ ...s, loading: true }))
    fn().then((data) => live && set({ data, error: null, loading: false }))
      .catch((error) => live && set({ data: null, error, loading: false }))
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  const reload = useCallback(() => setTick((t) => t + 1), [])
  return { ...state, reload }
}

export function Kpi({ label, value, sub, color }) {
  return (
    <div className="kpi">
      <div className="kpi-label">{color && <i style={{ background: color }} />}{label}</div>
      <div className="kpi-value">{value}</div>
      {sub && <div className="kpi-sub">{sub}</div>}
    </div>
  )
}

/** Dải dòng thời gian: mỗi ô là 1 khoảng bằng nhau trong [start, end], tô màu loại hoạt động chiếm nhiều nhất */
export function TimeStrip({ strip, start, end }) {
  if (!strip?.length) return <span className="muted small">Không có dữ liệu</span>
  const t0 = parseUtc(start).getTime()
  const step = (parseUtc(end).getTime() - t0) / strip.length
  const at = (i) => new Date(t0 + i * step).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })
  return (
    <div className="timestrip" role="img" aria-label="Dòng thời gian hoạt động">
      {strip.map((c, i) => (
        <span key={i} style={c ? { background: CAT[c].color } : undefined}
              title={c ? `${at(i)}–${at(i + 1)}: ${CAT[c].label}` : undefined} />
      ))}
    </div>
  )
}

/** Thanh ngang thể hiện tỉ lệ các loại thời gian */
export function SplitBar({ totals, height = 8 }) {
  const total = totals.total || 1
  return (
    <div className="splitbar" style={{ height }}>
      {['productive', 'neutral', 'unproductive', 'idle'].map((k) =>
        totals[k] ? (
          <span key={k} title={`${CAT[k].label}: ${fmtDur(totals[k])}`}
                style={{ width: `${(100 * totals[k]) / total}%`, background: CAT[k].color }} />
        ) : null)}
    </div>
  )
}

export function Legend() {
  return (
    <div className="legend">
      {Object.entries(CAT).map(([k, v]) => (
        <span key={k}><i style={{ background: v.color }} />{v.label}</span>
      ))}
    </div>
  )
}

export function CatTag({ cat }) {
  return <span className={`tag tag-${cat}`}>{CAT[cat]?.label ?? cat}</span>
}

export function Loading({ error }) {
  if (error) return <div className="card error">{error.message}</div>
  return <div className="loading">Đang tải…</div>
}
