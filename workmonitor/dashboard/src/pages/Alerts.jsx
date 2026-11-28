import { useState } from 'react'
import { api } from '../api'
import { Loading, SvgIcon, useAsync } from '../components'
import { fmtDateTime } from '../util'

const SEV_BADGE = {
  high: { label: 'Nghiêm trọng', color: 'var(--cat-bad, #dc2626)', bg: 'rgba(220, 38, 38, 0.12)' },
  medium: { label: 'Trung bình', color: '#ea580c', bg: 'rgba(234, 88, 12, 0.12)' },
  low: { label: 'Thấp', color: '#ca8a04', bg: 'rgba(202, 138, 4, 0.12)' },
}

export default function AlertsPage() {
  const [tab, setTab] = useState('events') // events | rules
  const { data: alertsData, reload: reloadAlerts, error: alertsErr } = useAsync(() => api('/api/alerts?limit=100'), [tab])
  const { data: rulesData, reload: reloadRules, error: rulesErr } = useAsync(() => api('/api/alert-rules'), [tab])

  const [ruleForm, setRuleForm] = useState({
    name: '',
    rule_type: 'domain',
    pattern: '',
    severity: 'medium',
    notify_telegram: true,
    notify_email: false,
    enabled: true,
  })
  const [ruleErr, setRuleErr] = useState('')
  const [sevFilter, setSevFilter] = useState('all')
  const [search, setSearch] = useState('')

  async function addRule(e) {
    e.preventDefault()
    setRuleErr('')
    try {
      await api('/api/alert-rules', { method: 'POST', body: ruleForm })
      setRuleForm({
        name: '',
        rule_type: 'domain',
        pattern: '',
        severity: 'medium',
        notify_telegram: true,
        notify_email: false,
        enabled: true,
      })
      reloadRules()
    } catch (err) {
      setRuleErr(err.message)
    }
  }

  async function toggleRule(r) {
    await api(`/api/alert-rules/${r.id}`, { method: 'PUT', body: { ...r, enabled: !r.enabled } })
    reloadRules()
  }

  async function deleteRule(r) {
    if (!confirm(`Xoá quy tắc "${r.name}"?`)) return
    await api(`/api/alert-rules/${r.id}`, { method: 'DELETE' })
    reloadRules()
  }

  async function markRead(alertId) {
    await api(`/api/alerts/${alertId}/read`, { method: 'POST' })
    reloadAlerts()
  }

  async function markAllRead() {
    await api('/api/alerts/mark-all-read', { method: 'POST' })
    reloadAlerts()
  }

  if (tab === 'events' && !alertsData) return <Loading error={alertsErr} />
  if (tab === 'rules' && !rulesData) return <Loading error={rulesErr} />

  const rawEvents = alertsData?.items || []
  const filteredEvents = rawEvents.filter((a) => {
    if (sevFilter !== 'all' && a.severity !== sevFilter) return false
    if (search) {
      const q = search.toLowerCase()
      return (
        a.employee_name.toLowerCase().includes(q) ||
        a.target.toLowerCase().includes(q) ||
        a.rule_name.toLowerCase().includes(q)
      )
    }
    return true
  })

  return (
    <div className="page">
      <div className="page-head row between wrap">
        <div>
          <h2>Cảnh báo vi phạm hành vi</h2>
          <p className="muted">
            Tự động giám sát, phát hiện truy cập website/ứng dụng cấm hoặc thời gian rảnh vượt ngưỡng và thông báo qua Telegram/Email.
          </p>
        </div>
        <div className="seg">
          <button className={tab === 'events' ? 'on' : ''} onClick={() => setTab('events')}>
            Lịch sử cảnh báo ({alertsData?.total || 0})
          </button>
          <button className={tab === 'rules' ? 'on' : ''} onClick={() => setTab('rules')}>
            Quy tắc ({rulesData?.length || 0})
          </button>
        </div>
      </div>

      {tab === 'events' && (
        <section className="card">
          <div className="card-head row between wrap" style={{ gap: 12 }}>
            <div className="row wrap" style={{ gap: 8 }}>
              <select value={sevFilter} onChange={(e) => setSevFilter(e.target.value)}>
                <option value="all">Tất cả mức độ</option>
                <option value="high">Nghiêm trọng (High)</option>
                <option value="medium">Trung bình (Medium)</option>
                <option value="low">Thấp (Low)</option>
              </select>
              <input
                placeholder="Tìm nhân viên, mục tiêu, quy tắc…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                style={{ width: 220 }}
              />
            </div>
            <button className="ghost small" onClick={markAllRead}>
              Đánh dấu tất cả đã đọc
            </button>
          </div>

          <table className="tbl">
            <thead>
              <tr>
                <th>Thời gian</th>
                <th>Nhân viên</th>
                <th>Mức độ</th>
                <th>Quy tắc & Mục tiêu</th>
                <th>Chi tiết tiêu đề</th>
                <th>Kênh gửi</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {filteredEvents.length === 0 ? (
                <tr>
                  <td colSpan={7} className="muted text-center" style={{ padding: '32px 0' }}>
                    Chưa có cảnh báo nào phù hợp.
                  </td>
                </tr>
              ) : (
                filteredEvents.map((a) => {
                  const b = SEV_BADGE[a.severity] || SEV_BADGE.medium
                  const d = fmtDateTime(a.occurred_at)
                  return (
                    <tr key={a.id} style={{ opacity: a.is_read ? 0.65 : 1 }}>
                      <td className="muted" style={{ whiteSpace: 'nowrap' }}>{d}</td>
                      <td>
                        <span className="strong">{a.employee_name}</span>
                        {a.employee_dept && <span className="muted small"> ({a.employee_dept})</span>}
                      </td>
                      <td>
                        <span
                          style={{
                            display: 'inline-block',
                            padding: '2px 8px',
                            borderRadius: 6,
                            fontSize: 12,
                            fontWeight: 600,
                            color: b.color,
                            backgroundColor: b.bg,
                          }}
                        >
                          {b.label}
                        </span>
                      </td>
                      <td>
                        <div className="strong">{a.rule_name}</div>
                        <code>{a.target}</code>
                      </td>
                      <td className="muted small" style={{ maxWidth: 260, wordBreak: 'break-word' }}>
                        {a.detail || '—'}
                      </td>
                      <td>
                        <div className="row" style={{ gap: 8, alignItems: 'center' }}>
                          {a.sent_telegram && (
                            <span className="row" style={{ gap: 4, alignItems: 'center' }} title="Đã gửi qua Telegram">
                              <SvgIcon name="send" size={13} /> Telegram
                            </span>
                          )}
                          {a.sent_email && (
                            <span className="row" style={{ gap: 4, alignItems: 'center' }} title="Đã gửi qua Email">
                              <SvgIcon name="mail" size={13} /> Email
                            </span>
                          )}
                          {!a.sent_telegram && !a.sent_email && <span className="muted">—</span>}
                        </div>
                      </td>
                      <td>
                        {!a.is_read && (
                          <button className="ghost small" onClick={() => markRead(a.id)}>
                            Đã đọc
                          </button>
                        )}
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </section>
      )}

      {tab === 'rules' && (
        <>
          <form className="card form" onSubmit={addRule} style={{ marginBottom: 16 }}>
            <h3>Thêm quy tắc cảnh báo mới</h3>
            <div className="row wrap" style={{ gap: 12 }}>
              <label style={{ flex: '1 1 200px' }}>
                Tên quy tắc
                <input
                  placeholder="VD: Chặn mạng xã hội trong giờ làm"
                  value={ruleForm.name}
                  onChange={(e) => setRuleForm({ ...ruleForm, name: e.target.value })}
                  required
                />
              </label>
              <label style={{ width: 140 }}>
                Loại vi phạm
                <select
                  value={ruleForm.rule_type}
                  onChange={(e) => setRuleForm({ ...ruleForm, rule_type: e.target.value })}
                >
                  <option value="domain">Website (tên miền)</option>
                  <option value="app">Ứng dụng (.exe)</option>
                  <option value="idle">Thời gian rảnh</option>
                </select>
              </label>
              <label style={{ flex: '1 1 220px' }}>
                {ruleForm.rule_type === 'idle' ? 'Số phút rảnh tối đa' : 'Giá trị khớp (phân tách bằng dấu phẩy)'}
                <input
                  placeholder={
                    ruleForm.rule_type === 'domain'
                      ? 'facebook.com, youtube.com, tiktok.com'
                      : ruleForm.rule_type === 'app'
                      ? 'steam.exe, utorrent.exe'
                      : '30'
                  }
                  value={ruleForm.pattern}
                  onChange={(e) => setRuleForm({ ...ruleForm, pattern: e.target.value })}
                  required
                />
              </label>
              <label style={{ width: 140 }}>
                Mức độ
                <select
                  value={ruleForm.severity}
                  onChange={(e) => setRuleForm({ ...ruleForm, severity: e.target.value })}
                >
                  <option value="high">Nghiêm trọng (High)</option>
                  <option value="medium">Trung bình (Medium)</option>
                  <option value="low">Thấp (Low)</option>
                </select>
              </label>
            </div>

            <div className="row wrap" style={{ gap: 16, marginTop: 8 }}>
              <label className="check">
                <input
                  type="checkbox"
                  checked={ruleForm.notify_telegram}
                  onChange={(e) => setRuleForm({ ...ruleForm, notify_telegram: e.target.checked })}
                />
                Gửi Telegram Bot
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={ruleForm.notify_email}
                  onChange={(e) => setRuleForm({ ...ruleForm, notify_email: e.target.checked })}
                />
                Gửi Email qua SMTP
              </label>
            </div>

            <div className="row" style={{ marginTop: 8 }}>
              <button className="primary" disabled={!ruleForm.name.trim() || !ruleForm.pattern.trim()}>
                Tạo quy tắc
              </button>
              {ruleErr && <span className="danger-text small">{ruleErr}</span>}
            </div>
          </form>

          <section className="card">
            <div className="card-head">
              <h3>Danh sách quy tắc ({rulesData.length})</h3>
            </div>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Tên quy tắc</th>
                  <th>Loại</th>
                  <th>Mẫu kiểm tra</th>
                  <th>Mức độ</th>
                  <th>Kênh gửi</th>
                  <th>Trạng thái</th>
                  <th>Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {rulesData.map((r) => {
                  const b = SEV_BADGE[r.severity] || SEV_BADGE.medium
                  return (
                    <tr key={r.id}>
                      <td className="strong">{r.name}</td>
                      <td className="muted">
                        {r.rule_type === 'domain' ? 'Website' : r.rule_type === 'app' ? 'Ứng dụng' : 'Thời gian rảnh'}
                      </td>
                      <td>
                        <code>{r.pattern}</code>
                      </td>
                      <td>
                        <span
                          style={{
                            display: 'inline-block',
                            padding: '2px 8px',
                            borderRadius: 6,
                            fontSize: 12,
                            fontWeight: 600,
                            color: b.color,
                            backgroundColor: b.bg,
                          }}
                        >
                          {b.label}
                        </span>
                      </td>
                      <td>
                        <span className="row wrap small" style={{ gap: 8, alignItems: 'center' }}>
                          {r.notify_telegram && (
                            <span className="row" style={{ gap: 4, alignItems: 'center' }}>
                              <SvgIcon name="send" size={13} /> Telegram
                            </span>
                          )}
                          {r.notify_email && (
                            <span className="row" style={{ gap: 4, alignItems: 'center' }}>
                              <SvgIcon name="mail" size={13} /> Email
                            </span>
                          )}
                          {!r.notify_telegram && !r.notify_email && '—'}
                        </span>
                      </td>
                      <td>
                        <button
                          className={r.enabled ? 'small primary' : 'small ghost'}
                          onClick={() => toggleRule(r)}
                        >
                          {r.enabled ? 'Đang bật' : 'Tạm tắt'}
                        </button>
                      </td>
                      <td>
                        <button className="ghost small danger-text" onClick={() => deleteRule(r)}>
                          Xóa
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </section>
        </>
      )}
    </div>
  )
}
