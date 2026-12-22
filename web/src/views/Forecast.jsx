import { Download } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { SIZES, useApp } from '../App.jsx'
import { change, day, lower, num, pct, since } from '../format.js'
import { inkOf } from '../palette.js'
import { Choice, Working } from '../parts/basics.jsx'
import Chart from '../parts/Chart.jsx'
import PriceFile from '../parts/PriceFile.jsx'
import Splitter from '../parts/Splitter.jsx'

const INK = '#1f2733'
const SPANS = { quarter: '3 tháng', year: '1 năm', five: '5 năm' }
const VERDICT = { better: 'Tốt hơn rõ rệt', tie: 'Chưa thấy khác biệt rõ', worse: 'Kém hơn rõ rệt' }

export default function Forecast() {
  const { item, series, market, state, ui, remember, results, jobs, run, setTab } = useApp()
  const { horizon, level, span } = ui
  const [picked, setPicked] = useState(null)

  // Khoá gồm cả giá mới nhất, nên giá đổi thì dự báo cũ tự hết hiệu lực.
  const key = series && `forecast-${item.id}-${series.dates.at(-1)}-${series.close.at(-1)}-${state.machine.chronos}`
  const data = results[key]
  const working = jobs[key]
  const busy = Object.entries(jobs).some(([k, j]) => k.startsWith('forecast-') && j?.stage)
  useEffect(() => {
    if (key && !market.loading && !data && !working && !busy) run(key, `/api/forecast/${item.id}`)
  }, [key, market.loading, data, working, busy, run, item.id])

  const past = useMemo(() => series && since(series, span), [series, span])
  const color = inkOf(item.id)
  const days = Number(horizon)
  const model = data && (data.models.includes(picked) ? picked : data.main)

  const { lines, band } = useMemo(() => {
    if (!past) return {}
    const price = { name: 'Giá thực tế', color: INK, dates: past.dates, values: past.close }
    if (!data) return { lines: [price] }
    const path = data.paths[model]
    const dates = [data.last_date, ...data.dates.slice(0, days)]
    const cut = (values) => [data.last_price, ...values.slice(0, days)]
    const [low, high] = path[level]
    return {
      lines: [price, { name: 'Dự báo', color, dates, values: cut(path.mid), tag: num(path.mid[days - 1], data.last_price) }],
      band: { name: `Khoảng ${level}%`, dates, low: cut(low), high: cut(high) },
    }
  }, [past, data, model, days, level, color])

  if (!series) {
    return market.loading ? <Working stage="Đang tải giá" /> : (
      <div className="column">
        <h2 className="answer">{item.yahoo ? `Không tải được giá ${lower(item.name)}.` : `${item.name} chưa có nguồn giá miễn phí.`}</h2>
        <p className="support">{item.yahoo ? 'Kiểm tra mạng rồi bấm nút tải lại ở đầu danh sách, hoặc dùng file giá của bạn.' : 'Tải file giá lịch sử lên để xem biểu đồ và dự báo. Cần ít nhất 400 ngày giao dịch để dự báo.'}</p>
        <PriceFile />
      </div>
    )
  }

  const when = state.horizons[horizon]
  const report = results[`news-${item.id}`]?.report
  const year = since(series, 'year').close
  const [yearLow, yearHigh] = [Math.min(...year), Math.max(...year)]
  const moved = change(series, span)

  return (
    <div className="split" style={{ '--rail': `${ui.rail}px` }}>
      <div className="column">
        {data ? <Answer {...{ data, model, horizon, level, when }} unit={item.unit} /> : (
          <>
            <h2 className="answer is-waiting">Giá {lower(item.name)} {Math.abs(moved) < 0.0005 ? 'gần như không đổi' : `đã ${moved > 0 ? 'tăng' : 'giảm'} ${pct(Math.abs(moved))}`} trong {SPANS[span]} qua.</h2>
            {working?.error ? (
              <p className="bad" role="alert">{working.error} <button className="soft" onClick={() => run(key, `/api/forecast/${item.id}`)}>Tính lại dự báo</button></p>
            ) : <Working stage={working?.stage ?? (busy ? 'Đang chờ dự báo của mặt hàng trước xong' : 'Đang tải giá mới')} />}
          </>
        )}

        <div className="controls">
          <Choice label="Dự báo trước" options={state.horizons} value={horizon} onChange={(value) => remember({ horizon: value })} />
          <Choice label="Khoảng giá" options={{ 80: '80%', 95: '95%' }} value={level} onChange={(value) => remember({ level: value })} />
        </div>

        <Chart lines={lines} band={band} height={ui.chart} unit={item.unit} pending={!data && !working?.error}
          label={`Biểu đồ giá ${item.name}${data ? ` và dự báo ${when}` : ''}. Dùng phím mũi tên để xem từng ngày.`}
          extra={(d) => {
            const i = past.volume ? past.dates.indexOf(d) : -1
            return i >= 0 && past.volume[i] > 0 && <span><i />Khối lượng<em>{past.volume[i].toLocaleString('vi-VN')} hợp đồng</em></span>
          }} />
        <div className="under">
          <p className="quiet">{item.uploaded ? 'Giá từ file bạn tải lên.' : `${item.contract}.`}</p>
          <Choice label="Xem lại" options={SPANS} value={span} onChange={(value) => remember({ span: value })} />
        </div>
        <Splitter vertical label="Chiều cao biểu đồ" value={ui.chart} min={220} max={760} fallback={SIZES.chart} onChange={(chart) => remember({ chart })} />

        {data && <Quality {...{ data, horizon, level, model, when, color }} unit={item.unit} onPick={setPicked} />}
        <PriceFile compact />
      </div>

      <Splitter label="Độ rộng cột bên phải" value={ui.rail} min={230} max={560} fallback={SIZES.rail} grow={-1} onChange={(rail) => remember({ rail })} />
      <aside className="rail">
        {data && (
          <section>
            <h3>Vì sao dự báo như vậy</h3>
            <Reasons values={data.horizons[horizon].reasons} />
            <p className="quiet">Mỗi nhóm cộng vào hoặc trừ đi bao nhiêu phần trăm giá trong mô hình {data.main}.</p>
          </section>
        )}
        <section>
          <h3>Giá trong 1 năm qua</h3>
          <div className="range"><i style={{ left: `${((series.close.at(-1) - yearLow) / (yearHigh - yearLow || 1)) * 100}%` }} /></div>
          <p className="ends"><span>Thấp nhất<b>{num(yearLow, yearHigh)}</b></span><span>Cao nhất<b>{num(yearHigh)}</b></span></p>
        </section>
        <section>
          <h3>Tin tức nói gì</h3>
          {report ? <p>{report.headline}</p> : <p className="quiet">{state.saved.news[item.id] ? 'Đã có báo cáo tin tức cho mặt hàng này.' : 'Chưa đọc tin về mặt hàng này.'}</p>}
          <button className="soft" onClick={() => setTab('news')}>{report || state.saved.news[item.id] ? 'Mở báo cáo tin tức' : 'Đọc tin về giá'}</button>
          <p className="quiet">Tin tức không được cộng vào con số dự báo.</p>
        </section>
        {data && <section><Csv data={data} model={model} level={level} days={days} name={item.name} /></section>}
      </aside>
    </div>
  )
}

/** Câu trả lời đứng trước. Mô hình chưa chứng minh được là hơn giá hôm nay thì nói khoảng giá, không nói con số giữa. */
function Answer({ data, model, horizon, level, when, unit }) {
  const at = Number(horizon) - 1
  const path = data.paths[model]
  const [low, high] = path[level].map((v) => num(v[at], data.last_price))
  const middle = path.mid[at]
  const move = middle / data.last_price - 1
  const m = data.horizons[horizon].models[model]
  if (m.verdict === 'better') {
    const direction = Math.abs(move) < 0.0005 ? 'gần bằng hôm nay' : `${move > 0 ? 'cao' : 'thấp'} hơn hôm nay ${pct(Math.abs(move))}`
    return (
      <>
        <h2 className="answer">Sau {when}, giá nghiêng về khoảng <em>{num(middle, data.last_price)}</em>, {direction}.</h2>
        <p className="support">Khả năng {level}% giá nằm trong khoảng {low} đến {high} {unit}. Qua {m.n} lần thử trong 4 năm, mô hình sai ít hơn {pct(m.skill)} so với cách đoán giá không đổi.</p>
      </>
    )
  }
  return (
    <>
      <h2 className="answer">Sau {when}, giá nhiều khả năng nằm trong khoảng <em>{low} đến {high}</em>.</h2>
      <p className="support">
        {model === data.baseline
          ? `Khả năng này là ${level}%. Đây là mốc so sánh: coi như giá không đổi, khoảng giá lấy từ mức dao động thực tế.`
          : `Khả năng này là ${level}%. ${m.verdict === 'worse' ? 'Mô hình đang đoán kém hơn cách coi giá không đổi' : 'Mô hình chưa đoán tốt hơn rõ rệt so với cách coi giá không đổi'}, nên hãy dùng khoảng giá thay vì con số giữa là ${num(middle, data.last_price)}.`}
      </p>
    </>
  )
}

function Reasons({ values }) {
  const reach = Math.max(...values.map(([, v]) => Math.abs(v))) || 1
  return (
    <ul className="reasons">
      {values.map(([label, v]) => (
        <li key={label}>
          <span>{label}</span><b>{pct(v, true)}</b>
          <i style={{ '--from': `${50 + (Math.min(v, 0) / reach) * 50}%`, '--size': `${(Math.abs(v) / reach) * 50}%` }} />
        </li>
      ))}
    </ul>
  )
}

function Quality({ data, horizon, level, model, when, unit, color, onPick }) {
  const { ui, remember } = useApp()
  const h = data.horizons[horizon]
  const lines = useMemo(() => [
    { name: 'Giá thực tế', color: INK, dates: h.dates, values: h.actual },
    { name: `Dự báo trước ${when}`, color, dates: h.dates, values: h.models[model].predicted },
  ], [h, model, when, color])
  return (
    <section className="quality">
      <h2>Trước đây đoán đúng tới đâu</h2>
      <p className="support">Mỗi tuần trong 4 năm qua, mô hình đoán giá {when} sau mà chỉ dùng dữ liệu có trước ngày đó.</p>
      <p className="legend"><span><i style={{ background: INK }} />Giá thực tế</span><span><i style={{ background: color }} />{model} đoán trước {when}</span></p>
      <Chart lines={lines} height={ui.backtest} unit={unit} label={`Giá thực tế và giá đã dự báo trước đó ${when}. Dùng phím mũi tên để xem từng lần.`} />
      <Splitter vertical label="Chiều cao biểu đồ kiểm định" value={ui.backtest} min={160} max={620} fallback={SIZES.backtest} onChange={(backtest) => remember({ backtest })} />
      <div className="scroll" tabIndex={0} role="region" aria-label="So sánh các mô hình">
        <table>
          <thead>
            <tr><th scope="col">Mô hình</th><th scope="col">Sai số trung bình</th><th scope="col">So với đoán giá không đổi</th><th scope="col">Đúng hướng</th><th scope="col">Rơi trong khoảng {level}%</th></tr>
          </thead>
          <tbody>
            {data.models.map((name) => {
              const m = h.models[name]
              return (
                <tr key={name} data-picked={name === model || undefined}>
                  <th scope="row"><button aria-pressed={name === model} onClick={() => onPick(name)}>{name}</button></th>
                  <td>{pct(m.mape)}</td>
                  <td>{name === data.baseline ? 'Mốc so sánh' : <>{m.skill > 0 ? 'Thấp' : 'Cao'} hơn {pct(Math.abs(m.skill))}<small>{VERDICT[m.verdict]}</small></>}</td>
                  <td>{m.hit_rate === null ? '—' : pct(m.hit_rate)}</td>
                  <td>{m.coverage[level] === null ? '—' : pct(m.coverage[level])}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="quiet">
        Bấm tên mô hình để xem dự báo riêng của nó. Chuỗi giá nối các hợp đồng gần nhất và chưa bù chênh lệch ngày chuyển hợp đồng, nên kết quả tốt ở thép HRC và thịt heo có thể một phần do bước nhảy này.
        {data.models.includes('Chronos-3') && ' Chronos-3 đã học dữ liệu công khai tới giữa tháng 1/2025, nên kết quả của nó trước thời điểm đó có thể đẹp hơn thực tế.'}
      </p>
    </section>
  )
}

function Csv({ data, model, level, days, name }) {
  const save = () => {
    const path = data.paths[model]
    const rows = data.dates.slice(0, days).map((d, i) => [day(d), path.mid[i], path[level][0][i], path[level][1][i]].map((v) => String(v).replace('.', ',')).join(';'))
    const text = `\ufeffNgày;Dự báo;Cận dưới ${level}%;Cận trên ${level}%\n${rows.join('\n')}`
    const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([text], { type: 'text/csv' })), download: `Dự báo ${name} ${data.last_date}.csv` })
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 10000)
  }
  return <button className="soft" onClick={save}><Download size={16} />Tải bảng dự báo</button>
}
