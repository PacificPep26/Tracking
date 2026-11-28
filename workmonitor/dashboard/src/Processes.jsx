import { useEffect, useState } from 'react'
import { api } from './api'
import { Loading, useAsync } from './components'
import { fmtDateTime, timeAgo } from './util'

const fmtMem = (b) => (b >= 2 ** 30 ? `${(b / 2 ** 30).toFixed(1)} GB` : `${(b / 2 ** 20).toFixed(1)} MB`)

/** Danh sách tiến trình đang chạy trên máy nhân viên — giống tab Processes của Task Manager. */
export default function Processes({ empId }) {
  const { data, error, reload } = useAsync(() => api(`/api/employees/${empId}/processes`), [empId])
  const [q, setQ] = useState('')
  const [sort, setSort] = useState({ key: 'memory', dir: -1 })
  const [showBg, setShowBg] = useState(true)

  useEffect(() => { const t = setInterval(reload, 15000); return () => clearInterval(t) }, [reload])

  if (!data) return <Loading error={error} />
  if (!data.taken_at) return <div className="card muted">Chưa nhận được danh sách tiến trình từ agent.</div>

  const ql = q.toLowerCase()
  const match = (p) => !ql || p.name.toLowerCase().includes(ql) || p.windows.some((w) => w.toLowerCase().includes(ql))
    || String(p.pid) === ql || p.exe.toLowerCase().includes(ql)
  const cmp = (a, b) => {
    const va = a[sort.key], vb = b[sort.key]
    return (typeof va === 'string' ? va.localeCompare(vb) : va - vb) * sort.dir
  }
  const apps = data.processes.filter((p) => p.windows.length && match(p)).sort(cmp)
  const bg = data.processes.filter((p) => !p.windows.length && match(p)).sort(cmp)
  const memPct = data.memory_total ? Math.round((100 * data.memory_used) / data.memory_total) : 0

  const Th = ({ k, children, num }) => (
    <th className={`sortable ${num ? 'num' : ''}`}
        onClick={() => setSort({ key: k, dir: sort.key === k ? -sort.dir : (k === 'name' ? 1 : -1) })}>
      {children}{sort.key === k ? (sort.dir > 0 ? ' ▲' : ' ▼') : ''}
    </th>
  )

  const Row = ({ p }) => (
    <tr className={p.foreground ? 'fg' : ''}>
      <td>
        <div className="strong">{p.name}{p.foreground && <span className="tag tag-productive" style={{ marginLeft: 6 }}>Đang dùng</span>}</div>
        {p.windows.map((w, i) => <div key={i} className="muted small ellipsis" style={{ maxWidth: 520 }}>▸ {w}</div>)}
        {!p.windows.length && p.exe && <div className="muted small ellipsis" style={{ maxWidth: 520 }}>{p.exe}</div>}
      </td>
      <td className="num muted">{p.pid}</td>
      <td className="muted">{p.user}</td>
      <td className="num"><span className={p.cpu >= 20 ? 'hot' : ''}>{p.cpu.toFixed(1)}%</span></td>
      <td className="num"><span className={p.memory >= 2 ** 30 ? 'hot' : ''}>{fmtMem(p.memory)}</span></td>
      <td className="nowrap muted small">{fmtDateTime(p.started)}</td>
    </tr>
  )

  return (
    <section className="card">
      <div className="card-head">
        <div className="row">
          <h3>Tiến trình đang chạy</h3>
          <span className="muted small">cập nhật {timeAgo(data.taken_at)} · CPU {data.cpu_total.toFixed(0)}% · RAM {fmtMem(data.memory_used)} / {fmtMem(data.memory_total)} ({memPct}%)</span>
        </div>
        <div className="row">
          <label className="check small"><input type="checkbox" checked={showBg} onChange={(e) => setShowBg(e.target.checked)} />Tiến trình nền</label>
          <input placeholder="Tìm tên, PID, cửa sổ…" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
      </div>
      <table className="tbl">
        <thead><tr><Th k="name">Tên</Th><Th k="pid" num>PID</Th><Th k="user">Người dùng</Th>
          <Th k="cpu" num>CPU</Th><Th k="memory" num>RAM</Th><Th k="started">Khởi động</Th></tr></thead>
        <tbody>
          <tr className="group"><td colSpan={6}>Ứng dụng ({apps.length})</td></tr>
          {apps.map((p) => <Row key={p.pid} p={p} />)}
          {showBg && <tr className="group"><td colSpan={6}>Tiến trình nền ({bg.length})</td></tr>}
          {showBg && bg.map((p) => <Row key={p.pid} p={p} />)}
        </tbody>
      </table>
    </section>
  )
}
