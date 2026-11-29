import { useState } from 'react'
import { api } from '../api'
import { Loading, SvgIcon, useAsync } from '../components'
import { fmtDateTime } from '../util'

const ACTION_MAP = {
  view_live: { label: 'Xem trực tiếp', color: '#2563eb', bg: 'rgba(37, 99, 235, 0.1)' },
  view_screenshot: { label: 'Xem ảnh chụp', color: '#7c3aed', bg: 'rgba(124, 58, 237, 0.1)' },
  export_attendance: { label: 'Xuất Excel', color: '#16a34a', bg: 'rgba(22, 163, 74, 0.1)' },
  update_settings: { label: 'Đổi cài đặt', color: '#d97706', bg: 'rgba(217, 119, 6, 0.1)' },
  change_password: { label: 'Đổi mật khẩu', color: '#ea580c', bg: 'rgba(234, 88, 12, 0.1)' },
  update_employee: { label: 'Sửa nhân viên', color: '#0891b2', bg: 'rgba(8, 145, 178, 0.1)' },
  delete_employee: { label: 'Xóa nhân viên', color: '#dc2626', bg: 'rgba(220, 38, 38, 0.1)' },
}

export default function AuditLogs() {
  const [actionFilter, setActionFilter] = useState('all')
  const [search, setSearch] = useState('')
  const { data, loading, error, reload } = useAsync(() => api('/api/audit-logs?limit=200'), [])

  const logs = (data || []).filter((l) => {
    if (actionFilter !== 'all' && l.action !== actionFilter) return false
    if (!search) return true
    const q = search.toLowerCase()
    return (
      (l.username || '').toLowerCase().includes(q) ||
      (l.target_name || '').toLowerCase().includes(q) ||
      (l.detail || '').toLowerCase().includes(q) ||
      (l.ip_address || '').includes(q)
    )
  })

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>Nhật ký kiểm toán (Audit Trail)</h2>
          <div className="muted small">
            Ghi vết minh bạch 100% mọi hành vi xem màn hình, tải ảnh và xuất báo cáo của quản trị viên
          </div>
        </div>
        <div className="spacer" />
        <button
          className="ghost small"
          onClick={reload}
          style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
        >
          <SvgIcon name="clock" size={14} />
          Làm mới
        </button>
      </div>

      <div
        style={{
          background: 'rgba(37, 99, 235, 0.05)',
          border: '1px solid rgba(37, 99, 235, 0.2)',
          padding: '12px 16px',
          borderRadius: '8px',
          marginBottom: '20px',
          display: 'flex',
          alignItems: 'center',
          gap: '12px',
        }}
      >
        <SvgIcon name="shield" size={20} style={{ color: 'var(--accent)', flexShrink: 0 }} />
        <div style={{ fontSize: '13px', lineHeight: 1.5 }}>
          <b>Bảo vệ an toàn thông tin & Chống lạm quyền:</b> Mọi thao tác truy cập dữ liệu nhạy cảm của nhân viên
          (mở live, xem ảnh màn hình, tải dữ liệu) đều được hệ thống ghi nhận tự động vào cơ sở dữ liệu và không thể chỉnh sửa.
        </div>
      </div>

      <section className="card">
        <div className="card-head row between wrap" style={{ gap: 12 }}>
          <div className="row wrap" style={{ gap: 8 }}>
            <select value={actionFilter} onChange={(e) => setActionFilter(e.target.value)}>
              <option value="all">Tất cả hành động</option>
              <option value="view_live">Xem trực tiếp</option>
              <option value="view_screenshot">Xem ảnh màn hình</option>
              <option value="export_attendance">Xuất file Excel</option>
              <option value="update_settings">Đổi cài đặt</option>
              <option value="change_password">Đổi mật khẩu</option>
              <option value="update_employee">Sửa nhân viên</option>
              <option value="delete_employee">Xóa nhân viên</option>
            </select>
            <input
              placeholder="Tìm theo người thực hiện, đối tượng, IP…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ width: 280 }}
            />
          </div>
          <div className="muted small" style={{ alignSelf: 'center' }}>
            Tổng cộng: <b>{logs.length}</b> bản ghi
          </div>
        </div>

        {loading && <Loading error={error} />}

        {!loading && logs.length === 0 && (
          <div className="empty" style={{ padding: '40px 20px', textAlign: 'center' }}>
            Chưa có nhật ký hoạt động nào phù hợp.
          </div>
        )}

        {!loading && logs.length > 0 && (
          <table className="tbl hover">
            <thead>
              <tr>
                <th style={{ width: 160 }}>Thời gian</th>
                <th style={{ width: 120 }}>Quản trị viên</th>
                <th style={{ width: 130 }}>Hành động</th>
                <th style={{ width: 150 }}>Đối tượng</th>
                <th style={{ width: 110 }}>IP</th>
                <th>Chi tiết hoạt động</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((l) => {
                const act = ACTION_MAP[l.action] || { label: l.action, color: 'var(--muted)', bg: 'var(--hover)' }
                return (
                  <tr key={l.id}>
                    <td className="small muted">{fmtDateTime(l.created_at)}</td>
                    <td>
                      <span className="strong" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                        <span style={{ width: 6, height: 6, borderRadius: '50%', background: 'var(--accent)' }} />
                        {l.username}
                      </span>
                    </td>
                    <td>
                      <span
                        style={{
                          display: 'inline-block',
                          padding: '3px 8px',
                          borderRadius: '4px',
                          fontSize: '12px',
                          fontWeight: 500,
                          color: act.color,
                          backgroundColor: act.bg,
                        }}
                      >
                        {act.label}
                      </span>
                    </td>
                    <td className="strong">{l.target_name || '—'}</td>
                    <td className="small">
                      <code>{l.ip_address || '—'}</code>
                    </td>
                    <td className="small" style={{ wordBreak: 'break-word' }}>
                      {l.detail}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}
