import { Plus, RefreshCw, Settings } from 'lucide-react'
import { useApp } from '../App.jsx'
import { change, num, pct, PERIODS, since } from '../format.js'

function Spark({ values }) {
  const step = Math.max(1, Math.floor(values.length / 60))
  const points = values.filter((_, i) => i % step === 0 || i === values.length - 1)
  const [low, high] = [Math.min(...points), Math.max(...points)]
  const at = (v, i) => `${((i / (points.length - 1)) * 100).toFixed(1)},${(25 - ((v - low) / (high - low || 1)) * 22).toFixed(1)}`
  return (
    <svg className="spark" viewBox="0 0 100 28" preserveAspectRatio="none" aria-hidden="true">
      <polyline points={points.map(at).join(' ')} vectorEffect="non-scaling-stroke" />
    </svg>
  )
}

export default function List({ current, view, onOpen, onView }) {
  const { state, market, ui, remember, loadMarket } = useApp()
  return (
    <nav className="list" aria-label="Hàng hoá">
      <div className="list-top">
        <label>
          <span>Thay đổi trong</span>
          <select value={ui.period} onChange={(e) => remember({ period: e.target.value })}>
            {Object.entries(PERIODS).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select>
        </label>
        <button className="icon" onClick={() => loadMarket(true)} disabled={market.loading} aria-label="Tải lại giá" title="Tải lại giá">
          <RefreshCw size={17} className={market.loading ? 'spin' : undefined} />
        </button>
      </div>
      {market.error && <p className="list-error" role="alert">{market.error} Bấm nút tải lại để thử tiếp.</p>}
      <ul>
        {state.commodities.map((c) => {
          const series = market.prices[c.id]
          const moved = series && change(series, ui.period)
          return (
            <li key={c.id}>
              <button aria-current={current === c.id ? 'page' : undefined} onClick={() => onOpen(c.id)}>
                <span className="name" title={c.name}>{c.name}</span>
                {series && <Spark values={since(series, ui.period).close} />}
                <span className="price">{series ? num(series.close.at(-1)) : '—'}<small className="unit">{c.unit}</small></span>
                <span className={`moved ${moved > 0 ? 'up' : moved < 0 ? 'down' : ''}`}>{series ? pct(moved, true) : 'Chưa có giá'}</span>
              </button>
            </li>
          )
        })}
      </ul>
      <div className="list-end">
        <button aria-current={view === 'add' ? 'page' : undefined} onClick={() => onView('add')}><Plus size={17} />Thêm mặt hàng</button>
        <button aria-current={view === 'settings' ? 'page' : undefined} onClick={() => onView('settings')}><Settings size={17} />Cài đặt</button>
      </div>
    </nav>
  )
}
