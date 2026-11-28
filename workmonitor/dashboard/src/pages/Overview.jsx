import { useEffect, useState } from 'react'
import LiveView from '../LiveView'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, downloadFile, qs } from '../api'
import { CatTag, Kpi, Legend, Loading, SplitBar, SvgIcon, TimeStrip, useAsync } from '../components'
import { CAT, fmtDur, fmtTime, presetRange, timeAgo, tzOffset } from '../util'

export default function Overview({ preset }) {
  const [live, setLive] = useState(null)
  const [viewMode, setViewMode] = useState('employees') // employees | attendance
  const [exporting, setExporting] = useState(false)
  const { data, error, loading, reload } = useAsync(
    () => api('/api/reports/summary?' + qs(presetRange(preset))), [preset])
  const attendance = useAsync(
    () => api('/api/reports/attendance?' + qs({ ...presetRange(preset), tz_offset: tzOffset() })),
    [preset]
  )

  useEffect(() => { const t = setInterval(reload, 60_000); return () => clearInterval(t) }, [reload])

  async function handleExportExcel() {
    setExporting(true)
    try {
      const q = qs({ ...presetRange(preset), tz_offset: tzOffset() })
      await downloadFile(`/api/reports/export/attendance?${q}`, `Bao_cao_cham_cong_${preset}.xlsx`)
    } catch (err) {
      alert(err.message)
    } finally {
      setExporting(false)
    }
  }

  if (!data) return <Loading error={error} />
  const { team, employees, top_activities } = data
  const online = employees.filter((e) => e.online).length
  const chart = employees
    .filter((e) => e.totals.total > 0)
    .map((e) => ({ name: e.display_name, ...Object.fromEntries(
      ['productive', 'neutral', 'unproductive', 'idle'].map((k) => [k, +(e.totals[k] / 3600).toFixed(2)])) }))

  return (
    <div className={`page ${loading ? 'dim' : ''}`}>
      <div className="kpis">
        <Kpi label="Nhân viên trực tuyến" value={`${online}/${employees.length}`} sub="agent gửi dữ liệu < 3 phút" />
        <Kpi label="Năng suất trung bình" value={`${team.productivity_pct}%`} sub="thời gian năng suất / thời gian hoạt động" />
        <Kpi label="Thời gian hoạt động" value={fmtDur(team.active)} color={CAT.productive.color}
             sub={`Năng suất ${fmtDur(team.productive)}`} />
        <Kpi label="Không năng suất" value={fmtDur(team.unproductive)} color={CAT.unproductive.color}
             sub={`Rảnh ${fmtDur(team.idle)}`} />
      </div>

      <div className="grid-2">
        <section className="card">
          <div className="card-head"><h3>Phân bổ thời gian theo nhân viên (giờ)</h3><Legend /></div>
          {chart.length ? (
            <ResponsiveContainer width="100%" height={Math.max(220, chart.length * 44)}>
              <BarChart data={chart} layout="vertical" margin={{ left: 20, right: 16 }}>
                <CartesianGrid horizontal={false} stroke="var(--line)" />
                <XAxis type="number" tick={{ fontSize: 12, fill: 'var(--muted)' }} />
                <YAxis type="category" dataKey="name" width={130} tick={{ fontSize: 12, fill: 'var(--text)' }} />
                <Tooltip formatter={(v, k) => [`${v} giờ`, CAT[k].label]} cursor={{ fill: 'var(--hover)' }} />
                {['productive', 'neutral', 'unproductive', 'idle'].map((k) => (
                  <Bar key={k} dataKey={k} stackId="a" fill={CAT[k].color} maxBarSize={22} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          ) : <p className="muted">Chưa có dữ liệu trong khoảng thời gian này.</p>}
        </section>

        <section className="card">
          <div className="card-head"><h3>Ứng dụng & website dùng nhiều nhất</h3></div>
          <table className="tbl">
            <tbody>
              {top_activities.map((a) => (
                <tr key={a.name}>
                  <td className="ellipsis">{a.name}</td>
                  <td><CatTag cat={a.category} /></td>
                  <td className="num">{fmtDur(a.seconds)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>

      <section className="card">
        <div className="card-head row between wrap" style={{ gap: 10 }}>
          <div className="row wrap" style={{ gap: 12, alignItems: 'center' }}>
            <h3>{viewMode === 'employees' ? 'Danh sách nhân viên' : 'Bảng chấm công & Chuyên cần'}</h3>
            <div className="seg">
              <button className={viewMode === 'employees' ? 'on' : ''} onClick={() => setViewMode('employees')}>
                Nhân viên ({employees.length})
              </button>
              <button className={viewMode === 'attendance' ? 'on' : ''} onClick={() => setViewMode('attendance')}>
                Chấm công {attendance.data ? `(${attendance.data.length})` : ''}
              </button>
            </div>
          </div>
          <button className="primary small" onClick={handleExportExcel} disabled={exporting} style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <SvgIcon name="download" size={14} />
            {exporting ? 'Đang xuất…' : 'Xuất Excel (.xlsx)'}
          </button>
        </div>

        {viewMode === 'employees' && (
          <table className="tbl hover">
            <thead>
              <tr>
                <th>Nhân viên</th><th>Trạng thái</th><th>Bắt đầu</th><th>Kết thúc</th>
                <th className="num">Hoạt động</th><th className="num">Năng suất</th>
                <th style={{ width: '28%', minWidth: 200 }}>Dòng thời gian</th><th style={{ width: '12%' }}>Phân bổ</th><th />
              </tr>
            </thead>
            <tbody>
              {employees.map((e) => (
                <tr key={e.id} onClick={() => (location.hash = `#/employee/${e.id}`)}>
                  <td>
                    <div className="strong">{e.display_name}</div>
                    <div className="muted small">{e.department || e.hostname}</div>
                  </td>
                  <td>
                    <span className={`status ${!e.enabled ? 'off' : e.online ? (e.current_idle ? 'idle' : 'on') : 'off'}`}>
                      {!e.enabled ? 'Đã tắt' : e.online ? (e.current_idle ? 'Đang rảnh' : e.current_app || 'Trực tuyến') : timeAgo(e.last_seen)}
                    </span>
                  </td>
                  <td>{fmtTime(e.first_activity)}</td>
                  <td>{fmtTime(e.last_activity)}</td>
                  <td className="num">{fmtDur(e.totals.active)}</td>
                  <td className="num strong">{e.totals.active ? `${e.totals.productivity_pct}%` : '—'}</td>
                  <td><TimeStrip strip={e.strip} start={data.range.start} end={data.range.end} /></td>
                  <td>{e.totals.total ? <SplitBar totals={e.totals} /> : <span className="muted small">—</span>}</td>
                  <td className="num">
                    {e.online && e.enabled && (
                      <button className="ghost small-btn" title="Xem màn hình trực tiếp"
                              onClick={(ev) => { ev.stopPropagation(); setLive(e) }}>● Xem</button>
                    )}
                  </td>
                </tr>
              ))}
              {!employees.length && (
                <tr><td colSpan={9} className="muted">Chưa có agent nào đăng ký. Xem hướng dẫn cài agent trong mục Cài đặt.</td></tr>
              )}
            </tbody>
          </table>
        )}

        {viewMode === 'attendance' && (
          <table className="tbl">
            <thead>
              <tr>
                <th>Ngày</th>
                <th>Nhân viên</th>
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
                <tr><td colSpan={8} className="muted text-center" style={{ padding: '24px 0' }}>Đang tải bảng chấm công…</td></tr>
              ) : attendance.data.length === 0 ? (
                <tr><td colSpan={8} className="muted text-center" style={{ padding: '24px 0' }}>Không có dữ liệu chấm công trong khoảng thời gian này.</td></tr>
              ) : (
                attendance.data.map((r, i) => {
                  const isLate = r.late_minutes > 0 || r.early_leave_minutes > 0
                  return (
                    <tr key={`${r.employee_id}-${r.date}`} style={{ background: isLate ? 'rgba(239, 68, 68, 0.04)' : undefined }}>
                      <td>
                        <span className="strong">{r.date_display}</span>
                        <span className="muted small"> ({r.weekday})</span>
                      </td>
                      <td>
                        <span className="strong" style={{ cursor: 'pointer', color: 'var(--accent)' }}
                              onClick={() => (location.hash = `#/employee/${r.employee_id}`)}>
                          {r.employee_name}
                        </span>
                        {r.department && <span className="muted small"> · {r.department}</span>}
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
        )}
      </section>
      {live && <LiveView emp={live} onClose={() => setLive(null)} />}
    </div>
  )
}
