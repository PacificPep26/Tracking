import { useState } from 'react'
import { api } from '../api'
import { CatTag, Loading, useAsync } from '../components'
import { CAT } from '../util'

export default function Rules() {
  const { data, error, reload } = useAsync(() => api('/api/rules'), [])
  const [f, setF] = useState({ match_type: 'domain', pattern: '', category: 'productive' })
  const [filter, setFilter] = useState('')
  const [err, setErr] = useState('')

  async function add(e) {
    e.preventDefault(); setErr('')
    try { await api('/api/rules', { method: 'POST', body: f }); setF({ ...f, pattern: '' }); reload() }
    catch (e) { setErr(e.message) }
  }
  async function change(r, category) {
    await api(`/api/rules/${r.id}`, { method: 'PUT', body: { ...r, category } }); reload()
  }
  async function del(r) { await api(`/api/rules/${r.id}`, { method: 'DELETE' }); reload() }

  if (!data) return <Loading error={error} />
  const rows = data.filter((r) => r.pattern.includes(filter.toLowerCase()))

  return (
    <div className="page">
      <div className="page-head">
        <h2>Phân loại ứng dụng & website</h2>
        <p className="muted">
          Quy tắc theo <b>website</b> được ưu tiên trước <b>ứng dụng</b>. Website khớp cả tên miền con
          (VD <code>google.com</code> khớp <code>mail.google.com</code>). Ứng dụng khớp theo tên tiến trình
          (VD <code>excel.exe</code>). Những gì chưa có quy tắc được tính là <i>Trung tính</i>.
        </p>
      </div>

      <form className="card row wrap" onSubmit={add}>
        <select value={f.match_type} onChange={(e) => setF({ ...f, match_type: e.target.value })}>
          <option value="domain">Website</option><option value="app">Ứng dụng</option>
        </select>
        <input className="grow" placeholder={f.match_type === 'domain' ? 'vd: youtube.com' : 'vd: zalo.exe'}
               value={f.pattern} onChange={(e) => setF({ ...f, pattern: e.target.value })} />
        <select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>
          {['productive', 'unproductive', 'neutral'].map((c) => <option key={c} value={c}>{CAT[c].label}</option>)}
        </select>
        <button className="primary" disabled={!f.pattern.trim()}>Thêm quy tắc</button>
        {err && <div className="error">{err}</div>}
      </form>

      <section className="card">
        <div className="card-head">
          <h3>{data.length} quy tắc</h3>
          <input placeholder="Tìm…" value={filter} onChange={(e) => setFilter(e.target.value)} />
        </div>
        <table className="tbl">
          <thead><tr><th>Loại</th><th>Mẫu</th><th>Phân loại</th><th /></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="muted">{r.match_type === 'domain' ? 'Website' : 'Ứng dụng'}</td>
                <td className="strong">{r.pattern}</td>
                <td>
                  <div className="row tight">
                    {['productive', 'unproductive', 'neutral'].map((c) => (
                      <button key={c} className={`chip ${r.category === c ? 'on' : ''}`} onClick={() => change(r, c)}>
                        {r.category === c ? <CatTag cat={c} /> : CAT[c].label}
                      </button>
                    ))}
                  </div>
                </td>
                <td className="num"><button className="link danger-text" onClick={() => del(r)}>Xoá</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
