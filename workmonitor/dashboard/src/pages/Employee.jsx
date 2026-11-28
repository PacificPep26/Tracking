import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, downloadFile, qs } from '../api'
import { CatTag, Kpi, Legend, Loading, SplitBar, SvgIcon, useAsync } from '../components'
import LiveView from '../LiveView'
import Processes from '../Processes'
import { CAT, fmtDateTime, fmtDur, fmtTime, presetRange, timeAgo, tzOffset } from '../util'

export default function EmployeePage({ id, preset }) {
  const range = presetRange(preset)
  const report = useAsync(
    () => api(`/api/reports/employee/${id}?` + qs({ ...range, tz_offset: tzOffset() })), [id, preset])
  const shots = useAsync(
    () => api('/api/screenshots?' + qs({ employee_id: id, ...range })), [id, preset])
  const [tab, setTab] = useState('activity')
  const [editing, setEditing] = useState(false)
  const [exporting, setExporting] = useState(false)

  const attendance = useAsync(
    () => api('/api/reports/attendance?' + qs({ ...range, tz_offset: tzOffset(), employee_id: id })),
    [id, preset]
  )

  async function handleExportExcel() {
    setExporting(true)
    try {
      const q = qs({ ...range, tz_offset: tzOffset(), employee_id: id })
      await downloadFile(`/api/reports/export/attendance?${q}`, `Bao_cao_${emp.display_name}_${preset}.xlsx`)
    } catch (err) {
      alert(err.message)
    } finally {
      setExporting(false)
    }
  }

  if (!report.data) return <Loading error={report.error} />
  const { employee: emp, totals, hourly, top_apps, top_domains, timeline } = report.data
  const hours = hourly.map((h) => ({ ...h, label: `${h.hour}h`,
    ...Object.fromEntries(['productive', 'neutral', 'unproductive', 'idle'].map((k) => [k, +(h[k] / 60).toFixed(1)])) }))
  const firstH = hours.findIndex((h) => h.productive + h.neutral + h.unproductive + h.idle > 0)
  const lastH = 23 - [...hours].reverse().findIndex((h) => h.productive + h.neutral + h.unproductive + h.idle > 0)
  const visible = firstH < 0 ? hours.slice(8, 18) : hours.slice(Math.min(firstH, 8), Math.max(lastH, 17) + 1)

  return (
    <div className={`page ${report.loading ? 'dim' : ''}`}>
      <div className="page-head">
        <a href="#/" className="back">← Tổng quan</a>
        <div className="row">
          <div>
            <h2>{emp.display_name}</h2>
            <div className="muted">
              {emp.department && <>{emp.department} · </>}{emp.os_user}@{emp.hostname} · agent {emp.agent_version} ·{' '}
              <span className={`status ${emp.online ? 'on' : 'off'}`}>{emp.online ? 'Trực tuyến' : timeAgo(emp.last_seen)}</span>
            </div>
          </div>
          <div className="spacer" />
          <div className="row" style={{ gap: 8 }}>
            <button className="primary small" onClick={handleExportExcel} disabled={exporting} style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              <SvgIcon name="download" size={14} />
              {exporting ? 'Đang xuất…' : 'Xuất Excel'}
            </button>
            <button className="ghost small" onClick={() => setEditing(true)}>Sửa thông tin</button>
          </div>
        </div>
      </div>

      {emp.enabled && <LiveView emp={emp} inline />}
      {editing && <EditEmployee emp={emp} onClose={(changed) => { setEditing(false); changed && report.reload() }} />}

      <div className="kpis">
        <Kpi label="Năng suất" value={totals.active ? `${totals.productivity_pct}%` : '—'} />
        <Kpi label="Hoạt động" value={fmtDur(totals.active)} color={CAT.productive.color}
             sub={`Năng suất ${fmtDur(totals.productive)} · Trung tính ${fmtDur(totals.neutral)}`} />
        <Kpi label="Không năng suất" value={fmtDur(totals.unproductive)} color={CAT.unproductive.color} />
        <Kpi label="Rảnh" value={fmtDur(totals.idle)} color={CAT.idle.color} />
      </div>
      {totals.total > 0 && <SplitBar totals={totals} height={10} />}

      <section className="card">
        <div className="card-head">
          <h3>Hoạt động theo giờ (phút{preset !== 'today' && preset !== 'yesterday' ? ', cộng dồn các ngày' : ''})</h3>
          <Legend />
        </div>
        <ResponsiveContainer width="100%" height={240}>
          <BarChart data={visible} margin={{ left: -10, right: 8 }}>
            <CartesianGrid vertical={false} stroke="var(--line)" />
            <XAxis dataKey="label" tick={{ fontSize: 12, fill: 'var(--muted)' }} />
            <YAxis tick={{ fontSize: 12, fill: 'var(--muted)' }} />
            <Tooltip formatter={(v, k) => [`${v} phút`, CAT[k].label]} cursor={{ fill: 'var(--hover)' }} />
            {['productive', 'neutral', 'unproductive', 'idle'].map((k) => (
              <Bar key={k} dataKey={k} stackId="a" fill={CAT[k].color} maxBarSize={36} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </section>

      <div className="tabs">
        {[['activity', 'Ứng dụng & website'],
          ['attendance', 'Chấm công'],
          ['processes', 'Tiến trình (Task Manager)'],
          ['timeline', 'Dòng thời gian'],
          ['shots', `Ảnh màn hình${shots.data ? ` (${shots.data.length})` : ''}`]].map(([k, l]) => (
          <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>
        ))}
      </div>

      {tab === 'attendance' && (
        <section className="card">
          <div className="card-head"><h3>Bảng chấm công theo ngày</h3></div>
          <table className="tbl">
            <thead>
              <tr>
                <th>Ngày</th>
                <th>Giờ đến</th>
                <th>Giờ về</th>
                <th className="num">Giờ làm việc</th>
                <th className="num">Giờ rảnh</th>
                <th className="num">% Năng suất</th>
                <th>Trạng thái chấm công</th>
              </tr>
            </thead>
            <tbody>
              {!attendance.data ? (
                <tr><td colSpan={7} className="muted text-center" style={{ padding: '24px 0' }}>Đang tải bảng chấm công…</td></tr>
              ) : attendance.data.length === 0 ? (
                <tr><td colSpan={7} className="muted text-center" style={{ padding: '24px 0' }}>Không có dữ liệu trong khoảng thời gian này.</td></tr>
              ) : (
                attendance.data.map((r) => {
                  const isLate = r.late_minutes > 0 || r.early_leave_minutes > 0
                  return (
                    <tr key={r.date} style={{ background: isLate ? 'rgba(239, 68, 68, 0.04)' : undefined }}>
                      <td>
                        <span className="strong">{r.date_display}</span>
                        <span className="muted small"> ({r.weekday})</span>
                      </td>
                      <td className="strong">{r.first_seen}</td>
                      <td className="strong">{r.last_seen}</td>
                      <td className="num">{r.active_hours}h</td>
                      <td className="num muted">{r.idle_hours}h</td>
                      <td className="num strong">{r.productivity_pct}%</td>
                      <td>
                        <span style={{
                          display: 'inline-block',
                          padding: '2px 8px',
                          borderRadius: 6,
                          fontSize: 12,
                          fontWeight: 600,
                          color: isLate ? '#dc2626' : '#16a34a',
                          backgroundColor: isLate ? 'rgba(220, 38, 38, 0.1)' : 'rgba(22, 163, 74, 0.1)',
                        }}>
                          {r.status}
                        </span>
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </section>
      )}

      {tab === 'activity' && (
        <div className="grid-2">
          <UsageTable title="Ứng dụng" rows={top_apps} />
          <UsageTable title="Website" rows={top_domains} empty="Chưa ghi nhận website nào" />
        </div>
      )}
      {tab === 'processes' && <Processes empId={id} />}
      {tab === 'timeline' && <Timeline items={timeline} />}
      {tab === 'shots' && <Screenshots state={shots} />}
    </div>
  )
}

function UsageTable({ title, rows, empty = 'Không có dữ liệu' }) {
  const max = rows[0]?.seconds || 1
  return (
    <section className="card">
      <div className="card-head"><h3>{title}</h3></div>
      <table className="tbl">
        <tbody>
          {rows.map((r) => (
            <tr key={r.name}>
              <td className="ellipsis" style={{ maxWidth: 220 }}>{r.name}</td>
              <td><CatTag cat={r.category} /></td>
              <td style={{ width: '30%' }}>
                <div className="meter"><span style={{ width: `${(100 * r.seconds) / max}%`, background: CAT[r.category].color }} /></div>
              </td>
              <td className="num">{fmtDur(r.seconds)}</td>
            </tr>
          ))}
          {!rows.length && <tr><td className="muted">{empty}</td></tr>}
        </tbody>
      </table>
    </section>
  )
}

function Timeline({ items }) {
  const rows = [...items].reverse()
  return (
    <section className="card">
      <table className="tbl">
        <thead><tr><th>Thời gian</th><th className="num">Thời lượng</th><th>Ứng dụng</th><th>Cửa sổ / website</th><th>Loại</th></tr></thead>
        <tbody>
          {rows.map((t, i) => (
            <tr key={i}>
              <td className="nowrap">{fmtDateTime(t.start)} – {fmtTime(t.end)}</td>
              <td className="num">{fmtDur(t.duration)}</td>
              <td>{t.category === 'idle' ? <span className="muted">—</span> : t.app}</td>
              <td className="ellipsis" style={{ maxWidth: 420 }}>
                {t.category === 'idle' ? <span className="muted">Không có thao tác</span> : <>{t.domain && <b>{t.domain} · </b>}{t.title}</>}
              </td>
              <td><CatTag cat={t.category} /></td>
            </tr>
          ))}
          {!rows.length && <tr><td colSpan={5} className="muted">Không có dữ liệu</td></tr>}
        </tbody>
      </table>
    </section>
  )
}

function useImage(id) {
  const [url, setUrl] = useState(null)
  useEffect(() => {
    let u, live = true
    api(`/api/screenshots/${id}/image`, { raw: true }).then((r) => r.blob()).then((b) => {
      u = URL.createObjectURL(b); live ? setUrl(u) : URL.revokeObjectURL(u)
    }).catch(() => {})
    return () => { live = false; u && URL.revokeObjectURL(u) }
  }, [id])
  return url
}

function Thumb({ shot, onOpen }) {
  const url = useImage(shot.id)
  return (
    <button className="thumb" onClick={() => onOpen(shot)}>
      {url ? <img src={url} alt="" loading="lazy" /> : <div className="ph" />}
      <div className="thumb-meta"><b>{fmtDateTime(shot.taken_at)}</b><span className="ellipsis">{shot.app}</span></div>
    </button>
  )
}

function Lightbox({ shot, onClose }) {
  const url = useImage(shot.id)
  useEffect(() => {
    const k = (e) => e.key === 'Escape' && onClose()
    addEventListener('keydown', k)
    return () => removeEventListener('keydown', k)
  }, [onClose])
  return (
    <div className="lightbox" onClick={onClose}>
      {url && <img src={url} alt="" />}
      <div className="lb-cap">{fmtDateTime(shot.taken_at)} · {shot.app} · {shot.title}</div>
    </div>
  )
}

function Screenshots({ state }) {
  const [open, setOpen] = useState(null)
  if (!state.data) return <Loading error={state.error} />
  if (!state.data.length) return <div className="card muted">Không có ảnh màn hình trong khoảng thời gian này.</div>
  return (
    <>
      <div className="thumbs">{state.data.map((s) => <Thumb key={s.id} shot={s} onOpen={setOpen} />)}</div>
      {open && <Lightbox shot={open} onClose={() => setOpen(null)} />}
    </>
  )
}

function EditEmployee({ emp, onClose }) {
  const [f, setF] = useState({ display_name: emp.display_name, department: emp.department, enabled: emp.enabled })
  const [err, setErr] = useState('')
  async function save() {
    try { await api(`/api/employees/${emp.id}`, { method: 'PATCH', body: f }); onClose(true) } catch (e) { setErr(e.message) }
  }
  async function remove() {
    if (!confirm(`Xoá ${emp.display_name} và toàn bộ dữ liệu (kể cả ảnh màn hình)?`)) return
    await api(`/api/employees/${emp.id}`, { method: 'DELETE' })
    location.hash = '#/'
  }
  return (
    <div className="modal-bg" onClick={() => onClose(false)}>
      <div className="card modal" onClick={(e) => e.stopPropagation()}>
        <h3>Sửa thông tin nhân viên</h3>
        <label>Họ tên<input value={f.display_name} onChange={(e) => setF({ ...f, display_name: e.target.value })} /></label>
        <label>Phòng ban<input value={f.department} onChange={(e) => setF({ ...f, department: e.target.value })} /></label>
        <label className="check"><input type="checkbox" checked={f.enabled}
          onChange={(e) => setF({ ...f, enabled: e.target.checked })} />Cho phép agent gửi dữ liệu</label>
        {err && <div className="error">{err}</div>}
        <div className="row">
          <button className="danger" onClick={remove}>Xoá nhân viên</button>
          <div className="spacer" />
          <button className="ghost" onClick={() => onClose(false)}>Huỷ</button>
          <button className="primary" onClick={save}>Lưu</button>
        </div>
      </div>
    </div>
  )
}
