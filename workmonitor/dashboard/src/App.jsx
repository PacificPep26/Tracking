import { useEffect, useState } from 'react'
import { api, auth, setUnauthorizedHandler } from './api'
import Login from './pages/Login'
import Overview from './pages/Overview'
import EmployeePage from './pages/Employee'
import LiveGrid from './pages/LiveGrid'
import AlertsPage from './pages/Alerts'
import Rules from './pages/Rules'
import AuditLogs from './pages/AuditLogs'
import Settings from './pages/Settings'
import { PRESETS } from './util'

// Router tối giản dựa trên hash: #/ , #/employee/3 , #/rules , #/settings
function useHashRoute() {
  const [hash, setHash] = useState(location.hash || '#/')
  useEffect(() => {
    const h = () => setHash(location.hash || '#/')
    addEventListener('hashchange', h)
    return () => removeEventListener('hashchange', h)
  }, [])
  return hash.slice(1)
}

export default function App() {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(!!auth.token)
  const [preset, setPreset] = useState('today')
  const [unreadAlerts, setUnreadAlerts] = useState(0)
  const route = useHashRoute()

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null))
    if (auth.token) api('/api/auth/me').then(setUser).catch(() => {}).finally(() => setChecking(false))
  }, [])

  useEffect(() => {
    if (!user) return
    const fetchUnread = () => {
      api('/api/alerts/unread-count')
        .then((res) => setUnreadAlerts(res.unread || 0))
        .catch(() => {})
    }
    fetchUnread()
    const timer = setInterval(fetchUnread, 10000)
    return () => clearInterval(timer)
  }, [user, route])

  if (checking) return null
  if (!user) return <Login onLogin={setUser} />

  const empMatch = route.match(/^\/employee\/(\d+)/)
  const showRange = route === '/' || empMatch
  const logout = () => { auth.set(null); setUser(null) }
  const nav = [
    ['#/', 'Tổng quan', 'overview'],
    ['#/live', 'Trực tiếp', 'live'],
    ['#/alerts', 'Cảnh báo', 'alert'],
    ['#/rules', 'Phân loại', 'rules'],
    ['#/audit', 'Kiểm toán', 'audit'],
    ['#/settings', 'Cài đặt', 'settings'],
  ]

  return (
    <div className="shell">
      {/* máy tính: menu dọc bên trái; điện thoại: thanh menu cố định ở đáy (xem styles.css) */}
      <aside className="sidebar">
        <a className="brand" href="#/"><span className="dot" />WorkMonitor</a>
        <nav>
          {nav.map(([href, label, icon]) => (
            <a key={href} href={href} style={{ position: 'relative' }}
               className={(href === '#/' ? route === '/' || empMatch : '#' + route === href) ? 'active' : ''}>
              <Icon name={icon} />
              <span>{label}</span>
              {href === '#/alerts' && unreadAlerts > 0 && (
                <span style={{
                  marginLeft: 'auto',
                  background: '#dc2626',
                  color: '#fff',
                  fontSize: 10,
                  fontWeight: 700,
                  padding: '1px 6px',
                  borderRadius: 10,
                  lineHeight: '14px',
                }}>
                  {unreadAlerts > 99 ? '99+' : unreadAlerts}
                </span>
              )}
            </a>
          ))}
        </nav>
        <button className="ghost desktop-only" onClick={logout}>Đăng xuất</button>
      </aside>
      <div className="content">
        <header className={`topbar ${showRange ? '' : 'mobile-only'}`}>
          <a className="brand mobile-only" href="#/"><span className="dot" />WorkMonitor</a>
          <div className="spacer" />
          {showRange && (
            <div className="seg">
              {PRESETS.map((p) => (
                <button key={p.id} className={preset === p.id ? 'on' : ''} onClick={() => setPreset(p.id)}>
                  {p.label}
                </button>
              ))}
            </div>
          )}
          <button className="ghost mobile-only" onClick={logout}>Đăng xuất</button>
        </header>
        <main>
          {empMatch ? <EmployeePage id={+empMatch[1]} preset={preset} />
            : route === '/live' ? <LiveGrid />
            : route === '/alerts' ? <AlertsPage />
            : route === '/rules' ? <Rules />
            : route === '/audit' ? <AuditLogs />
            : route === '/settings' ? <Settings />
            : <Overview preset={preset} />}
        </main>
      </div>
    </div>
  )
}

const ICONS = {
  overview: 'M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z',
  live: 'M3 4h18v12H3zM8 20h8M12 16v4',
  alert: 'M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9M13.73 21a2 2 0 0 1-3.46 0',
  rules: 'M4 4h7l9 9-7 7-9-9zM8 8h.01',
  audit: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
  settings: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2V21a2 2 0 1 1-4 0v-.1A1.7 1.7 0 0 0 7 19.4l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 3 14H3a2 2 0 1 1 0-4h.1A1.7 1.7 0 0 0 4.6 7l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 10 3V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 2.9 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1A1.7 1.7 0 0 0 21 10h.1a2 2 0 1 1 0 4H21a1.7 1.7 0 0 0-1.6 1z',
}

function Icon({ name }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICONS[name]} /></svg>
  )
}
