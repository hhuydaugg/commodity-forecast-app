import { Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { get, post, remove } from '#api'
import { useApp } from '../App.jsx'
import { day, num } from '../format.js'

/** Dùng file giá của người dùng. Luôn cho xem lại ngày và giá đọc được trước khi dùng. */
export default function PriceFile({ compact }) {
  const { item, setState, setMarket, loadMarket } = useApp()
  const input = useRef(null)
  const [file, setFile] = useState(null)
  const [found, setFound] = useState(null)
  const [error, setError] = useState('')

  const send = async (chosen, save) => {
    const form = new FormData()
    form.append('file', chosen)
    form.append('save', save)
    setError('')
    try {
      const reply = await post(`/api/prices/${item.id}`, form)
      if (!save) {
        setFound(reply)
        return
      }
      setMarket((m) => ({ ...m, prices: { ...m.prices, [item.id]: reply.series } }))
      setState(await get('/api/state'))
      setFound(null)
    } catch (e) {
      setFound(null)
      setError(e.message)
    }
  }
  const back = async () => {
    setState(await remove(`/api/prices/${item.id}`))
    setMarket((m) => ({ ...m, prices: Object.fromEntries(Object.entries(m.prices).filter(([c]) => c !== item.id)) }))
    loadMarket()
  }

  const form = (
    <div className="price-file">
      <input ref={input} type="file" accept=".csv,.xlsx" hidden onChange={(e) => {
        const chosen = e.target.files[0]
        e.target.value = ''
        if (chosen) {
          setFile(chosen)
          send(chosen, false)
        }
      }} />
      <p className="tools">
        <button className="soft" onClick={() => input.current.click()}><Upload size={16} />Chọn file CSV hoặc Excel</button>
        {item.uploaded && <button className="soft" onClick={back}>{item.yahoo ? 'Quay lại giá Yahoo Finance' : 'Bỏ file đang dùng'}</button>}
      </p>
      <p className="quiet">Cần một cột ngày và một cột giá. App hiểu ngày kiểu 31/12/2026 và số kiểu 1.234,5.</p>
      {error && <p className="bad" role="alert">{error}</p>}
      {found && (
        <div className="preview" role="status">
          <p><b>Đọc được {found.days.toLocaleString('vi-VN')} ngày giá</b>, từ {day(found.first)} đến {day(found.last)}. Giá mới nhất là <b>{num(found.close)}</b>{item.unit && ` ${item.unit}`}.</p>
          {found.skipped > 0 && <p className="bad">Bỏ {found.skipped} dòng không đọc được ngày hoặc giá.</p>}
          <button className="solid" onClick={() => send(file, true)}>Dùng file này</button>
        </div>
      )}
    </div>
  )
  return compact ? <details className="attach"><summary><Upload size={16} />Dùng file giá của bạn</summary>{form}</details> : form
}
