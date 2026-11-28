import { useEffect, useState } from 'react'
import { api } from '../api'
import { Loading, useAsync } from '../components'

export default function Settings() {
  const { data, error } = useAsync(() => api('/api/settings'), [])
  const [f, setF] = useState(null)
  const [msg, setMsg] = useState('')
  const [pw, setPw] = useState({ old_password: '', new_password: '' })
  const [pwMsg, setPwMsg] = useState('')
  const [testTgMsg, setTestTgMsg] = useState('')
  const [testMailMsg, setTestMailMsg] = useState('')

  useEffect(() => { if (data) setF(data) }, [data])
  if (!f) return <Loading error={error} />

  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked
    : e.target.type === 'number' ? +e.target.value : e.target.value })

  async function save(e) {
    e.preventDefault(); setMsg('')
    try { setF(await api('/api/settings', { method: 'PUT', body: f })); setMsg('Đã lưu cài đặt thành công.') }
    catch (e) { setMsg(e.message) }
  }
  async function changePw(e) {
    e.preventDefault(); setPwMsg('')
    try { await api('/api/auth/password', { method: 'POST', body: pw }); setPw({ old_password: '', new_password: '' }); setPwMsg('Đã đổi mật khẩu') }
    catch (e) { setPwMsg(e.message) }
  }

  async function testNotification(channel) {
    if (channel === 'telegram') setTestTgMsg('Đang gửi...')
    else setTestMailMsg('Đang gửi...')
    try {
      const res = await api('/api/settings/test-notification', { method: 'POST', body: { channel } })
      if (channel === 'telegram') setTestTgMsg('✅ ' + res.message)
      else setTestMailMsg('✅ ' + res.message)
    } catch (err) {
      if (channel === 'telegram') setTestTgMsg('❌ ' + err.message)
      else setTestMailMsg('❌ ' + err.message)
    }
  }

  const server = location.origin

  return (
    <div className="page narrow">
      <h2>Cài đặt</h2>

      <form className="card form" onSubmit={save}>
        <h3>Thu thập dữ liệu</h3>
        <label className="check"><input type="checkbox" checked={f.screenshots_enabled} onChange={set('screenshots_enabled')} />
          Chụp màn hình định kỳ</label>
        <label>Chu kỳ chụp màn hình (phút)
          <input type="number" min={1} max={240} value={f.screenshot_interval_min} onChange={set('screenshot_interval_min')} /></label>
        <label>Tính là "rảnh" sau bao lâu không thao tác (giây)
          <input type="number" min={30} max={3600} value={f.idle_threshold_sec} onChange={set('idle_threshold_sec')} /></label>
        <label>Chu kỳ agent gửi dữ liệu (giây)
          <input type="number" min={10} max={3600} value={f.upload_interval_sec} onChange={set('upload_interval_sec')} /></label>
        <label>Thời gian lưu trữ dữ liệu (ngày)
          <input type="number" min={1} max={3650} value={f.retention_days} onChange={set('retention_days')} /></label>
        <label>Nội dung thông báo hiển thị cho nhân viên
          <textarea rows={4} value={f.monitoring_notice} onChange={set('monitoring_notice')} /></label>
        <div className="row"><button className="primary">Lưu cài đặt</button><span className="muted">{msg}</span></div>
      </form>

      <form className="card form" onSubmit={save}>
        <h3>Cảnh báo vi phạm & Thông báo (Telegram / Email)</h3>
        <label className="check">
          <input type="checkbox" checked={f.alerts_enabled} onChange={set('alerts_enabled')} />
          Bật hệ thống cảnh báo tự động
        </label>
        <label>Thời gian giãn cách giữa các lần cảnh báo cùng mục tiêu (phút)
          <input type="number" min={1} max={1440} value={f.alert_cooldown_min} onChange={set('alert_cooldown_min')} />
        </label>

        <h4 style={{ marginTop: 12 }}>📱 Kênh Telegram Bot</h4>
        <label className="check">
          <input type="checkbox" checked={f.telegram_enabled} onChange={set('telegram_enabled')} />
          Bật gửi cảnh báo qua Telegram
        </label>
        <label>Telegram Bot Token
          <input type="password" placeholder="VD: 123456789:ABCdefGhIJKlmNoPQRstuVWXyz" value={f.telegram_bot_token || ''} onChange={set('telegram_bot_token')} />
        </label>
        <label>Telegram Chat ID (ID người nhận hoặc Group ID)
          <input placeholder="VD: 987654321 hoặc -100123456789" value={f.telegram_chat_id || ''} onChange={set('telegram_chat_id')} />
        </label>
        <div className="row" style={{ marginTop: 4 }}>
          <button type="button" className="ghost small" onClick={() => testNotification('telegram')}>
            Thử gửi tin nhắn Telegram
          </button>
          <span className="small">{testTgMsg}</span>
        </div>

        <h4 style={{ marginTop: 16 }}>✉️ Kênh Email qua SMTP</h4>
        <label className="check">
          <input type="checkbox" checked={f.email_enabled} onChange={set('email_enabled')} />
          Bật gửi cảnh báo qua Email
        </label>
        <div className="row wrap" style={{ gap: 8 }}>
          <label style={{ flex: '2 1 180px' }}>SMTP Host
            <input placeholder="smtp.gmail.com" value={f.smtp_host || ''} onChange={set('smtp_host')} />
          </label>
          <label style={{ flex: '1 1 80px' }}>Port
            <input type="number" value={f.smtp_port || 587} onChange={set('smtp_port')} />
          </label>
        </div>
        <div className="row wrap" style={{ gap: 8 }}>
          <label style={{ flex: '1 1 140px' }}>SMTP User / Tài khoản
            <input value={f.smtp_user || ''} onChange={set('smtp_user')} />
          </label>
          <label style={{ flex: '1 1 140px' }}>SMTP Mật khẩu ứng dụng
            <input type="password" value={f.smtp_password || ''} onChange={set('smtp_password')} />
          </label>
        </div>
        <div className="row wrap" style={{ gap: 8 }}>
          <label style={{ flex: '1 1 140px' }}>Email người gửi (From)
            <input placeholder="workmonitor@company.com" value={f.email_from || ''} onChange={set('email_from')} />
          </label>
          <label style={{ flex: '1 1 140px' }}>Email nhận cảnh báo (To)
            <input placeholder="it@company.com, sếp@company.com" value={f.email_to || ''} onChange={set('email_to')} />
          </label>
        </div>
        <div className="row" style={{ marginTop: 4 }}>
          <button type="button" className="ghost small" onClick={() => testNotification('email')}>
            Thử gửi Email
          </button>
          <span className="small">{testMailMsg}</span>
        </div>

        <div className="row" style={{ marginTop: 12 }}>
          <button className="primary">Lưu cấu hình thông báo</button>
          <span className="muted">{msg}</span>
        </div>
      </form>

      <section className="card form">
        <h3>Cài agent cho máy nhân viên</h3>
        <div style={{ marginBottom: 16 }}>
          <a href="/WorkMonitorClient.zip" download="WorkMonitorClient.zip" className="primary button" style={{ display: 'inline-flex', alignItems: 'center', gap: 8, textDecoration: 'none', padding: '10px 16px', borderRadius: '6px' }}>
            📥 Tải gói cài đặt tự động cho máy nhân viên (.zip)
          </a>
          <p className="muted small" style={{ marginTop: 8 }}>
            Gói đã cấu hình sẵn chế độ chạy ẩn hoàn toàn, tự khởi động cùng Windows mà không hiện thông báo hay icon khay.
          </p>
        </div>
        <ol className="steps">
          <li>Tải file <b>WorkMonitorClient.zip</b> ở nút trên (hoặc chép file qua USB sang máy mới).</li>
          <li>Giải nén thư mục, click đúp file <code>Cai_Dat_Tu_Dong.bat</code>.</li>
          <li>Agent sẽ tự động cài vào máy, chạy ẩn hoàn toàn và tự kết nối về Dashboard của bạn.</li>
        </ol>
        <p className="muted small">Enroll key: <code>{f.enroll_key}</code> · Địa chỉ Server: <code>{server}</code></p>
      </section>

      <form className="card form" onSubmit={changePw}>
        <h3>Đổi mật khẩu quản trị</h3>
        <label>Mật khẩu hiện tại<input type="password" value={pw.old_password} onChange={(e) => setPw({ ...pw, old_password: e.target.value })} /></label>
        <label>Mật khẩu mới (≥ 8 ký tự)<input type="password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></label>
        <div className="row"><button className="primary">Đổi mật khẩu</button><span className="muted">{pwMsg}</span></div>
      </form>
    </div>
  )
}
