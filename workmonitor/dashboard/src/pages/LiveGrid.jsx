import { useEffect } from 'react'
import { api } from '../api'
import { Loading, useAsync } from '../components'
import { useLiveFrame } from '../LiveView'

/** Lưới xem trực tiếp màn hình của mọi máy đang trực tuyến. Bấm vào ô để mở trang nhân viên. */
export default function LiveGrid() {
  const { data, error, reload } = useAsync(() => api('/api/employees'), [])
  useEffect(() => { const t = setInterval(reload, 30_000); return () => clearInterval(t) }, [reload])

  if (!data) return <Loading error={error} />
  const online = data.filter((e) => e.online && e.enabled)

  return (
    <div className="page">
      <div className="page-head">
        <h2>Xem trực tiếp</h2>
        <div className="muted">
          {online.length}/{data.length} máy đang trực tuyến · nhân viên được thông báo khi đang bị xem
        </div>
      </div>
      {online.length ? (
        <div className="live-grid">
          {online.map((e) => <LiveTile key={e.id} emp={e} />)}
        </div>
      ) : <div className="card muted">Không có máy nào đang trực tuyến.</div>}
    </div>
  )
}

function LiveTile({ emp }) {
  // shortcut: mỗi ô hỏi khung hình 2 giây/lần nhưng agent vẫn gửi 1 hình/giây; nhiều máy thì thêm tham số fps cho agent
  const { url, status } = useLiveFrame(emp.id, { intervalMs: 2000 })
  return (
    <a className="live-tile card" href={`#/employee/${emp.id}`}>
      <div className="live-screen">
        {url ? <img src={url} alt={`Màn hình ${emp.display_name}`} /> : <div className="spinner" />}
      </div>
      <div className="row">
        <span className={`status ${emp.current_idle ? 'idle' : 'on'}`} />
        <div className="grow">
          <div className="strong">{emp.display_name}</div>
          <div className="muted small ellipsis">{emp.current_idle ? 'Đang rảnh' : emp.current_app || emp.hostname}</div>
        </div>
        {status === 'stale' && <span className="live-badge stale">Mất tín hiệu</span>}
      </div>
    </a>
  )
}
