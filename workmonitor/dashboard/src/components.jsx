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

export function SvgIcon({ name, size = 16, style, className }) {
  const ICONS = {
    download: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3',
    monitor: 'M2 3h20v14H2zM8 21h8M12 17v4',
    bell: 'M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9M13.73 21a2 2 0 0 1-3.46 0',
    lock: 'M7 11V7a5 5 0 0 1 10 0v4M3 11h18v11H3z',
    send: 'M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z',
    mail: 'M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2zM22 6l-10 7L2 6',
    package: 'M16.5 9.4L7.5 4.21M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16zM3.27 6.96L12 12.01l8.73-5.05M12 22.08V12',
    shield: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
    clock: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 6v6l4 2',
    check: 'M20 6L9 17l-5-5',
    chevronDown: 'M6 9l6 6 6-6',
    chevronUp: 'M18 15l-6-6-6 6',
    external: 'M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6M15 3h6v6M10 14L21 3',
    fileText: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M16 13H8M16 17H8M10 9H8',
  }
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
         style={{ display: 'inline-block', verticalAlign: 'middle', ...style }} className={className}>
      <path d={ICONS[name] || ''} />
    </svg>
  )
}
