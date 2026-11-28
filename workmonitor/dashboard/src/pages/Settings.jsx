import { useEffect, useState } from 'react'
import { api } from '../api'
import { Loading, SvgIcon, useAsync } from '../components'

export default function Settings() {
  const { data, error } = useAsync(() => api('/api/settings'), [])
  const [f, setF] = useState(null)
  const [tab, setTab] = useState('deploy') // 'deploy' | 'monitor' | 'alerts' | 'account'
  const [msg, setMsg] = useState('')
  const [pw, setPw] = useState({ old_password: '', new_password: '' })
  const [pwMsg, setPwMsg] = useState('')
  const [testTgMsg, setTestTgMsg] = useState('')
  const [testMailMsg, setTestMailMsg] = useState('')
  const [showAdvancedNotify, setShowAdvancedNotify] = useState(false)

  useEffect(() => { if (data) setF(data) }, [data])
  if (!f) return <Loading error={error} />

  const set = (k) => (e) => setF({
    ...f,
    [k]: e.target.type === 'checkbox' ? e.target.checked
      : e.target.type === 'number' ? +e.target.value : e.target.value,
  })

  async function save(e) {
    e.preventDefault()
    setMsg('')
    try {
      setF(await api('/api/settings', { method: 'PUT', body: f }))
      setMsg('Đã lưu cài đặt thành công.')
      setTimeout(() => setMsg(''), 4000)
    } catch (e) {
      setMsg('Lỗi: ' + e.message)
    }
  }

  async function changePw(e) {
    e.preventDefault()
    setPwMsg('')
    try {
      await api('/api/auth/password', { method: 'POST', body: pw })
      setPw({ old_password: '', new_password: '' })
      setPwMsg('Đã đổi mật khẩu thành công.')
      setTimeout(() => setPwMsg(''), 4000)
    } catch (e) {
      setPwMsg('Lỗi: ' + e.message)
    }
  }

  async function testNotification(channel) {
    if (channel === 'telegram') setTestTgMsg('Đang gửi…')
    else setTestMailMsg('Đang gửi…')
    try {
      const res = await api('/api/settings/test-notification', { method: 'POST', body: { channel } })
      if (channel === 'telegram') setTestTgMsg(res.message)
      else setTestMailMsg(res.message)
    } catch (err) {
      if (channel === 'telegram') setTestTgMsg('Lỗi: ' + err.message)
      else setTestMailMsg('Lỗi: ' + err.message)
    }
  }

  const server = location.origin

  return (
    <div className="page narrow">
      <div className="page-head" style={{ marginBottom: 12 }}>
        <h2>Cài đặt hệ thống</h2>
      </div>

      {/* Thanh tab phân loại chức năng với vector icon chuyên nghiệp */}
      <div className="tabs" style={{ marginBottom: 20 }}>
        <button className={tab === 'deploy' ? 'on' : ''} onClick={() => setTab('deploy')}>
          <SvgIcon name="package" size={15} style={{ marginRight: 6 }} />
          Cài máy nhân viên
        </button>
        <button className={tab === 'monitor' ? 'on' : ''} onClick={() => setTab('monitor')}>
          <SvgIcon name="monitor" size={15} style={{ marginRight: 6 }} />
          Giám sát & Chấm công
        </button>
        <button className={tab === 'alerts' ? 'on' : ''} onClick={() => setTab('alerts')}>
          <SvgIcon name="bell" size={15} style={{ marginRight: 6 }} />
          Cảnh báo vi phạm
        </button>
        <button className={tab === 'account' ? 'on' : ''} onClick={() => setTab('account')}>
          <SvgIcon name="lock" size={15} style={{ marginRight: 6 }} />
          Mật khẩu quản trị
        </button>
      </div>

      {/* TAB 1: Cài đặt cho máy nhân viên */}
      {tab === 'deploy' && (
        <section className="card form">
          <h3>Thêm máy nhân viên mới vào hệ thống</h3>
          <p className="muted small" style={{ marginBottom: 16 }}>
            Bộ cài đặt đã được tích hợp sẵn <b>chế độ chạy ẩn 100%</b> (không icon khay, không thông báo) và <b>tự khởi động cùng Windows</b> mỗi khi mở máy.
          </p>

          <div style={{ background: 'var(--hover)', padding: '16px 20px', borderRadius: '8px', marginBottom: 20, border: '1px solid var(--line)' }}>
            <div style={{ fontWeight: 600, marginBottom: 8, fontSize: '15px' }}>Cách 1: Tải file cài đặt trực tiếp</div>
            <a
              href="/WorkMonitorClient.zip"
              download="WorkMonitorClient.zip"
              className="primary button"
              style={{ display: 'inline-flex', alignItems: 'center', gap: 8, textDecoration: 'none', padding: '10px 18px', borderRadius: '6px' }}
            >
              <SvgIcon name="download" size={16} />
              Tải gói cài đặt tự động (.zip)
            </a>
            <span className="muted small" style={{ marginLeft: 12 }}>Dung lượng ~19 MB</span>
          </div>

          <div style={{ background: 'var(--hover)', padding: '16px 20px', borderRadius: '8px', marginBottom: 20, border: '1px solid var(--line)' }}>
            <div style={{ fontWeight: 600, marginBottom: 8, fontSize: '15px' }}>Cách 2: Tải qua link GitHub (Nếu không có USB)</div>
            <p className="muted small" style={{ margin: '4px 0 8px 0' }}>
              Trên máy mới, mở trình duyệt truy cập kho lưu trữ GitHub để tải file <code>WorkMonitor_Cai_Dat_May_Con.zip</code>:
            </p>
            <a
              href="https://github.com/PacificPep26/Tracking"
              target="_blank"
              rel="noreferrer"
              style={{ color: 'var(--accent)', fontWeight: 500, display: 'inline-flex', alignItems: 'center', gap: 4 }}
            >
              https://github.com/PacificPep26/Tracking
              <SvgIcon name="external" size={13} />
            </a>
          </div>

          <div style={{ marginTop: 12 }}>
            <div style={{ fontWeight: 600, marginBottom: 8 }}>Quy trình cài đặt trên máy mới (3 bước):</div>
            <ol className="steps" style={{ paddingLeft: 20, lineHeight: 1.8 }}>
              <li>Tải file <b>.zip</b> về máy mới (qua nút bấm trên, qua GitHub, USB hoặc Zalo).</li>
              <li>Chuột phải chọn <b>Extract All… (Giải nén)</b> ra thư mục.</li>
              <li>Click đúp chuột vào file <b><code>Cai_Dat_Tu_Dong.bat</code></b> là xong.</li>
            </ol>
          </div>

          <div className="muted small" style={{ marginTop: 16, borderTop: '1px solid var(--line)', paddingTop: 12 }}>
            Địa chỉ Server kết nối: <code>{server}</code> · Mã Enroll Key: <code>{f.enroll_key}</code>
          </div>
        </section>
      )}

      {/* TAB 2: Cấu hình giám sát & Chấm công */}
      {tab === 'monitor' && (
        <form className="card form" onSubmit={save}>
          <h3>Khung giờ làm việc & Tính chấm công</h3>
          <p className="muted small" style={{ marginBottom: 16 }}>
            Khung giờ này dùng để hệ thống tự động xác định nhân viên <b>Đi muộn</b> hoặc <b>Về sớm</b> trong bảng chấm công và báo cáo Excel.
          </p>

          <div className="row wrap" style={{ gap: 16 }}>
            <label style={{ flex: '1 1 180px' }}>
              Giờ bắt đầu làm việc (Giờ)
              <input
                type="number"
                min={0}
                max={23}
                value={f.work_start_hour ?? 8}
                onChange={set('work_start_hour')}
              />
              <span className="muted small">Mặc định: 8 (08:00 sáng)</span>
            </label>
            <label style={{ flex: '1 1 180px' }}>
              Giờ kết thúc làm việc (Giờ)
              <input
                type="number"
                min={0}
                max={23}
                value={f.work_end_hour ?? 18}
                onChange={set('work_end_hour')}
              />
              <span className="muted small">Mặc định: 18 (18:00 tối)</span>
            </label>
          </div>

          <h3 style={{ marginTop: 24 }}>Quy chuẩn giám sát & Chụp ảnh</h3>

          <label className="check" style={{ marginBottom: 12 }}>
            <input type="checkbox" checked={f.screenshots_enabled} onChange={set('screenshots_enabled')} />
            Bật chụp ảnh màn hình định kỳ
          </label>

          <div className="row wrap" style={{ gap: 16 }}>
            <label style={{ flex: '1 1 180px' }}>
              Chu kỳ chụp ảnh (phút)
              <input
                type="number"
                min={1}
                max={120}
                value={f.screenshot_interval_min}
                onChange={set('screenshot_interval_min')}
              />
              <span className="muted small">Mỗi bao nhiêu phút chụp 1 lần</span>
            </label>

            <label style={{ flex: '1 1 180px' }}>
              Ngưỡng tính là "Rảnh" (giây)
              <input
                type="number"
                min={30}
                max={3600}
                value={f.idle_threshold_sec}
                onChange={set('idle_threshold_sec')}
              />
              <span className="muted small">Không chạm phím/chuột (300s = 5 phút)</span>
            </label>
          </div>

          <div className="row wrap" style={{ gap: 16, marginTop: 8 }}>
            <label style={{ flex: '1 1 180px' }}>
              Chu kỳ Agent gửi dữ liệu (giây)
              <input
                type="number"
                min={10}
                max={600}
                value={f.upload_interval_sec}
                onChange={set('upload_interval_sec')}
              />
              <span className="muted small">Gửi dữ liệu lên server (khuyên dùng: 60s)</span>
            </label>

            <label style={{ flex: '1 1 180px' }}>
              Thời hạn lưu trữ dữ liệu (ngày)
              <input
                type="number"
                min={1}
                max={3650}
                value={f.retention_days}
                onChange={set('retention_days')}
              />
              <span className="muted small">Tự động xóa lịch sử cũ hơn (ngày)</span>
            </label>
          </div>

          <div className="row" style={{ marginTop: 20 }}>
            <button className="primary">Lưu cài đặt</button>
            <span style={{ marginLeft: 12 }}>{msg}</span>
          </div>
        </form>
      )}

      {/* TAB 3: Cảnh báo vi phạm */}
      {tab === 'alerts' && (
        <form className="card form" onSubmit={save}>
          <h3>Cảnh báo vi phạm nội bộ</h3>
          <p className="muted small" style={{ marginBottom: 16 }}>
            Tự động phát hiện khi nhân viên mở website cấm (Facebook, Youtube, web game...), app không được phép hoặc ngồi chơi quá lâu.
          </p>

          <label className="check" style={{ marginBottom: 12 }}>
            <input type="checkbox" checked={f.alerts_enabled} onChange={set('alerts_enabled')} />
            Bật hệ thống bắt cảnh báo vi phạm
          </label>

          <label style={{ maxWidth: 360 }}>
            Thời gian giãn cách giữa các cảnh báo trùng (phút)
            <input
              type="number"
              min={1}
              max={1440}
              value={f.alert_cooldown_min}
              onChange={set('alert_cooldown_min')}
            />
            <span className="muted small">Tránh bị lặp lại nhiều lần cùng 1 vi phạm (VD: 15 phút)</span>
          </label>

          {/* Toggle mở rộng kết nối Bot bên ngoài nếu cần */}
          <div style={{ marginTop: 20, borderTop: '1px solid var(--line)', paddingTop: 16 }}>
            <button
              type="button"
              className="ghost small"
              onClick={() => setShowAdvancedNotify(!showAdvancedNotify)}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
            >
              <SvgIcon name={showAdvancedNotify ? 'chevronUp' : 'chevronDown'} size={14} />
              {showAdvancedNotify ? 'Ẩn bớt cấu hình Telegram / Email' : 'Tùy chọn nâng cao: Bật gửi thông báo qua Telegram / Email'}
            </button>
          </div>

          {showAdvancedNotify && (
            <div style={{ marginTop: 16, background: 'var(--hover)', padding: '16px', borderRadius: '8px' }}>
              <h4 style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <SvgIcon name="send" size={15} /> Kênh Telegram Bot
              </h4>
              <label className="check" style={{ margin: '8px 0' }}>
                <input type="checkbox" checked={f.telegram_enabled} onChange={set('telegram_enabled')} />
                Gửi cảnh báo tới Telegram
              </label>
              <div className="row wrap" style={{ gap: 12 }}>
                <label style={{ flex: '1 1 200px' }}>
                  Bot Token
                  <input placeholder="123456:ABC-DEF..." value={f.telegram_bot_token || ''} onChange={set('telegram_bot_token')} />
                </label>
                <label style={{ flex: '1 1 160px' }}>
                  Chat ID
                  <input placeholder="VD: 987654321" value={f.telegram_chat_id || ''} onChange={set('telegram_chat_id')} />
                </label>
              </div>
              <div className="row" style={{ marginTop: 6 }}>
                <button type="button" className="ghost small" onClick={() => testNotification('telegram')}>Thử gửi Telegram</button>
                <span className="small" style={{ marginLeft: 8 }}>{testTgMsg}</span>
              </div>

              <h4 style={{ marginTop: 20, display: 'flex', alignItems: 'center', gap: 6 }}>
                <SvgIcon name="mail" size={15} /> Kênh Email (SMTP)
              </h4>
              <label className="check" style={{ margin: '8px 0' }}>
                <input type="checkbox" checked={f.email_enabled} onChange={set('email_enabled')} />
                Gửi cảnh báo tới Email
              </label>
              <div className="row wrap" style={{ gap: 12 }}>
                <label style={{ flex: '2 1 180px' }}>SMTP Host<input placeholder="smtp.gmail.com" value={f.smtp_host || ''} onChange={set('smtp_host')} /></label>
                <label style={{ flex: '1 1 80px' }}>Port<input type="number" value={f.smtp_port || 587} onChange={set('smtp_port')} /></label>
              </div>
              <div className="row wrap" style={{ gap: 12 }}>
                <label style={{ flex: '1 1 160px' }}>Tài khoản SMTP<input value={f.smtp_user || ''} onChange={set('smtp_user')} /></label>
                <label style={{ flex: '1 1 160px' }}>Mật khẩu ứng dụng<input type="password" value={f.smtp_password || ''} onChange={set('smtp_password')} /></label>
              </div>
              <div className="row wrap" style={{ gap: 12 }}>
                <label style={{ flex: '1 1 160px' }}>Email người gửi (From)<input placeholder="monitor@company.com" value={f.email_from || ''} onChange={set('email_from')} /></label>
                <label style={{ flex: '1 1 160px' }}>Email nhận (To)<input placeholder="sep@company.com" value={f.email_to || ''} onChange={set('email_to')} /></label>
              </div>
              <div className="row" style={{ marginTop: 6 }}>
                <button type="button" className="ghost small" onClick={() => testNotification('email')}>Thử gửi Email</button>
                <span className="small" style={{ marginLeft: 8 }}>{testMailMsg}</span>
              </div>
            </div>
          )}

          <div className="row" style={{ marginTop: 20 }}>
            <button className="primary">Lưu cài đặt cảnh báo</button>
            <span style={{ marginLeft: 12 }}>{msg}</span>
          </div>
        </form>
      )}

      {/* TAB 4: Mật khẩu quản trị */}
      {tab === 'account' && (
        <form className="card form" onSubmit={changePw}>
          <h3>Đổi mật khẩu tài khoản quản trị (Admin)</h3>
          <p className="muted small" style={{ marginBottom: 16 }}>
            Bảo vệ bảng điều khiển WorkMonitor bằng mật khẩu an toàn.
          </p>

          <label style={{ maxWidth: 360 }}>
            Mật khẩu hiện tại
            <input type="password" value={pw.old_password} onChange={(e) => setPw({ ...pw, old_password: e.target.value })} required />
          </label>
          <label style={{ maxWidth: 360 }}>
            Mật khẩu mới (ít nhất 8 ký tự)
            <input type="password" minLength={8} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required />
          </label>

          <div className="row" style={{ marginTop: 16 }}>
            <button className="primary">Cập nhật mật khẩu</button>
            <span style={{ marginLeft: 12 }}>{pwMsg}</span>
          </div>
        </form>
      )}
    </div>
  )
}
