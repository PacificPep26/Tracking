import { useState } from 'react'
import { api, auth } from '../api'

export default function Login({ onLogin }) {
  const [username, setU] = useState('admin')
  const [password, setP] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setBusy(true); setErr('')
    try {
      const r = await api('/api/auth/login', { method: 'POST', body: { username, password } })
      auth.set(r.token)
      onLogin({ username: r.username })
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  return (
    <div className="login-wrap">
      <form className="card login" onSubmit={submit}>
        <div className="brand big"><span className="dot" />WorkMonitor</div>
        <p className="muted">Đăng nhập trang quản trị</p>
        <label>Tên đăng nhập<input value={username} onChange={(e) => setU(e.target.value)} autoFocus /></label>
        <label>Mật khẩu<input type="password" value={password} onChange={(e) => setP(e.target.value)} /></label>
        {err && <div className="error">{err}</div>}
        <button className="primary" disabled={busy}>{busy ? 'Đang đăng nhập…' : 'Đăng nhập'}</button>
      </form>
    </div>
  )
}
