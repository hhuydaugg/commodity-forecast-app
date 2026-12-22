import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { get, job, post } from '#api'
import List from './parts/List.jsx'
import Splitter from './parts/Splitter.jsx'
import { change, day, num, pct } from './format.js'
import { paletteOf } from './palette.js'
import AddCommodity from './views/AddCommodity.jsx'
import Companies from './views/Companies.jsx'
import Forecast from './views/Forecast.jsx'
import News from './views/News.jsx'
import Settings from './views/Settings.jsx'

const AppContext = createContext(null)
export const useApp = () => useContext(AppContext)

export const SIZES = { list: 296, rail: 300, chart: 340, backtest: 230 }
const TABS = { forecast: 'Dự báo', news: 'Tin tức', companies: 'Doanh nghiệp' }

export default function App() {
  const [state, setState] = useState(null)
  const [market, setMarket] = useState({ prices: {}, loading: true, error: '' })
  const [ui, setUi] = useState({ ...SIZES, period: 'quarter', horizon: '20', level: '80', span: 'year' })
  const [cid, setCid] = useState('steel')
  const [tab, setTab] = useState('forecast')
  const [view, setView] = useState('item')
  const [results, setResults] = useState({})
  const [jobs, setJobs] = useState({})
  const [fatal, setFatal] = useState('')
  const saving = useRef(0)

  const loadMarket = useCallback(async (reload = false) => {
    setMarket((m) => ({ ...m, loading: true, error: '' }))
    try {
      const prices = await get(reload ? '/api/market?reload=true' : '/api/market')
      setMarket({ prices, loading: false, error: '' })
    } catch (e) {
      setMarket((m) => ({ ...m, loading: false, error: e.message }))
    }
  }, [])

  useEffect(() => {
    (async () => {
      try {
        const first = await get('/api/state')
        setState(first)
        setUi((u) => ({ ...u, ...first.ui }))
        if (first.commodities.some((c) => c.id === first.ui.cid)) setCid(first.ui.cid)
        const saved = await get('/api/market?saved=true')
        setMarket((m) => (m.loading ? { ...m, prices: saved } : m))
      } catch (e) {
        setFatal(e.message)
        return
      }
      loadMarket()
    })()
  }, [loadMarket])

  /** Đổi kích thước khung hoặc lựa chọn hiển thị, và nhớ cho lần mở sau. */
  const remember = useCallback((values) => {
    setUi((u) => ({ ...u, ...values }))
    clearTimeout(saving.current)
    saving.current = setTimeout(() => post('/api/ui', values).catch(() => {}), 400)
  }, [])

  /** Chạy một việc lâu. Kết quả nằm ở results[key], tiến độ và lỗi ở jobs[key]; đổi trang không làm việc dừng lại. */
  const run = useCallback(async (key, url, body) => {
    const set = (value) => setJobs((j) => ({ ...j, [key]: value }))
    set({ stage: 'Đang bắt đầu' })
    try {
      const result = await job(url, body, (stage) => set({ stage }))
      setResults((r) => ({ ...r, [key]: result }))
      set(undefined)
      return result
    } catch (e) {
      set({ error: e.message })
      return null
    }
  }, [])

  const setResult = useCallback((key, value) => setResults((r) => ({ ...r, [key]: value })), [])

  if (fatal) return <main className="fatal"><h1>Không mở được ứng dụng</h1><p>{fatal}</p></main>
  if (!state) return <main className="fatal" aria-busy="true"><p>Đang mở…</p></main>

  const item = state.commodities.find((c) => c.id === cid) ?? state.commodities[0]
  const series = market.prices[item.id]
  const app = { state, setState, market, setMarket, loadMarket, ui, remember, results, setResult, jobs, run, item, series, setView, setTab }
  const open = (id) => {
    setCid(id)
    setView('item')
    remember({ cid: id })
  }
  const isItem = view === 'item'
  const moved = series && change(series, ui.period)

  return (
    <AppContext value={app}>
      <div className="window" style={{ ...(isItem ? paletteOf(item.id) : paletteOf('')), '--list': `${ui.list}px` }}>
        <List current={isItem ? item.id : null} view={view} onOpen={open} onView={setView} />
        <Splitter label="Độ rộng danh sách hàng hoá" value={ui.list} min={232} max={560} fallback={SIZES.list} onChange={(list) => remember({ list })} />
        <main className="sheet">
          {isItem && (
            <>
              <header className="head">
                <div className="who">
                  <h1>{item.name}</h1>
                  {series ? (
                    <p>
                      <b>{num(series.close.at(-1))}</b> {item.unit}
                      <span className={moved > 0 ? 'up' : moved < 0 ? 'down' : ''}>{pct(moved, true)}</span>
                      <small>{day(series.dates.at(-1))}</small>
                    </p>
                  ) : <p>Chưa có giá</p>}
                </div>
                <div className="tabs" role="tablist" aria-label="Nội dung">
                  {Object.entries(TABS).map(([id, label]) => (
                    <button key={id} role="tab" id={`tab-${id}`} aria-selected={tab === id} aria-controls="tab-body" tabIndex={tab === id ? 0 : -1}
                      onClick={() => setTab(id)}
                      onKeyDown={(e) => {
                        const ids = Object.keys(TABS)
                        const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
                        if (!step) return
                        const next = ids[(ids.indexOf(tab) + step + ids.length) % ids.length]
                        setTab(next)
                        document.getElementById(`tab-${next}`).focus()
                      }}>
                      {label}
                    </button>
                  ))}
                </div>
              </header>
              <div className="body" id="tab-body" role="tabpanel" aria-labelledby={`tab-${tab}`} key={`${item.id}-${tab}`}>
                {tab === 'forecast' && <Forecast />}
                {tab === 'news' && <News />}
                {tab === 'companies' && <Companies />}
              </div>
            </>
          )}
          {view === 'settings' && <Settings />}
          {view === 'add' && <AddCommodity onAdded={open} />}
        </main>
      </div>
    </AppContext>
  )
}
