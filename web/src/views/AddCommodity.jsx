import { useState } from 'react'
import { post } from '#api'
import { useApp } from '../App.jsx'

const FIELDS = [
  ['ticker', 'Mã giá', 'GC=F hoặc COMEX:GC1!', 'Mã trên Yahoo Finance, hoặc mã hay đường dẫn trên TradingView.'],
  ['name', 'Tên tiếng Việt', 'Vàng', ''],
  ['name_en', 'Tên tiếng Anh', 'Gold', 'Dùng để tìm tin quốc tế. Để trống cũng được.'],
  ['unit', 'Đơn vị', 'USD/ounce', ''],
]

export default function AddCommodity({ onAdded }) {
  const { setState, loadMarket } = useApp()
  const [values, setValues] = useState({ ticker: '', name: '', name_en: '', unit: '' })
  const [status, setStatus] = useState({})
  const add = async (e) => {
    e.preventDefault()
    setStatus({ busy: true })
    try {
      const reply = await post('/api/commodities', values)
      setState(reply.state)
      loadMarket()
      onAdded(reply.id)
    } catch (error) {
      setStatus({ error: error.message })
    }
  }
  return (
    <div className="body">
      <form className="column narrow" onSubmit={add}>
        <h1 className="answer">Thêm mặt hàng</h1>
        <p className="support">App kiểm tra mã có giá thật trên Yahoo Finance rồi mới thêm vào danh sách.</p>
        {FIELDS.map(([id, label, example, hint]) => (
          <label key={id} className="field">{label}
            <input value={values[id]} onChange={(e) => setValues({ ...values, [id]: e.target.value })} placeholder={example} />
            {hint && <small>{hint}</small>}
          </label>
        ))}
        <p className="go"><button className="solid" disabled={status.busy || !values.ticker.trim() || !values.name.trim()}>{status.busy ? 'Đang kiểm tra mã…' : 'Thêm mặt hàng'}</button></p>
        {status.error && <p className="bad" role="alert">{status.error}</p>}
      </form>
    </div>
  )
}
