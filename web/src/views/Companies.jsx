import { FileText, X } from 'lucide-react'
import { useState } from 'react'
import { wordUrl } from '#api'
import { SIZES, useApp } from '../App.jsx'
import { lower, moment, upper } from '../format.js'
import { Attachments, Cites, EMPTY_ATTACHMENTS, NeedKey, Points, Sources, withAttachments, Working } from '../parts/basics.jsx'
import Chat from '../parts/Chat.jsx'
import Splitter from '../parts/Splitter.jsx'
import { useSaved } from './News.jsx'

const IMPACT = { 'rủi ro': 'Rủi ro', 'cần theo dõi': 'Cần theo dõi', 'hưởng lợi': 'Hưởng lợi' }

export default function Companies() {
  const { item, state, jobs, run, ui, remember } = useApp()
  const [key, entry, opening] = useSaved('companies')
  const listed = [...new Set(item.industries.flatMap((i) => i.doanh_nghiep))]
  const [added, setAdded] = useState([])
  const [off, setOff] = useState([])
  const [name, setName] = useState('')
  const [borrowers, setBorrowers] = useState([])
  const [attached, setAttached] = useState(EMPTY_ATTACHMENTS)
  const [again, setAgain] = useState(false)
  const [active, setActive] = useState(null)
  const working = jobs[key]
  const chosen = [...listed, ...added].filter((n) => !off.includes(n))
  const blocked = Boolean(attached.pdf || attached.note.trim()) && !attached.consent
  const credits = (Math.min(5, Math.ceil(chosen.length / 3)) + 1) * 6 // mỗi lần tìm ba tên, cộng một lần tìm về ngành
  const toggle = (list, set, value, on) => set(on ? [...list, value] : list.filter((v) => v !== value))

  const start = async () => {
    const form = new FormData()
    form.append('chosen', JSON.stringify(chosen))
    if (await run(key, `/api/companies/${item.id}`, withAttachments(form, attached))) {
      setAgain(false)
      setAttached(EMPTY_ATTACHMENTS)
    }
  }
  const addName = (e) => {
    e.preventDefault()
    const clean = name.trim()
    if (clean && !listed.includes(clean) && !added.includes(clean)) setAdded([...added, clean])
    setOff(off.filter((n) => n !== clean))
    setName('')
  }

  const form = (
    <div className="ask">
      {item.industries.map((i) => (
        <fieldset key={i.nganh} className="names">
          <legend>{i.nganh}</legend>
          {i.doanh_nghiep.map((n) => (
            <label key={n}><input type="checkbox" checked={!off.includes(n)} onChange={(e) => toggle(off, setOff, n, !e.target.checked)} /><span>{n}</span></label>
          ))}
        </fieldset>
      ))}
      {added.length > 0 && (
        <fieldset className="names">
          <legend>Bạn vừa thêm</legend>
          {added.map((n) => <span key={n} className="added">{n}<button className="icon" aria-label={`Bỏ ${n}`} onClick={() => toggle(added, setAdded, n, false)}><X size={14} /></button></span>)}
        </fieldset>
      )}
      <form className="inline" onSubmit={addName}>
        <input value={name} onChange={(e) => setName(e.target.value)} aria-label="Tên doanh nghiệp" placeholder="Tên doanh nghiệp khác" />
        <button className="soft" disabled={!name.trim()}>Thêm doanh nghiệp</button>
      </form>
      <Attachments value={attached} onChange={setAttached} />
      <p className="go">
        <button className="solid" onClick={start} disabled={Boolean(working?.stage) || !chosen.length || !state.provider || blocked}>Đánh giá {chosen.length} doanh nghiệp</button>
        <span className="quiet">{blocked ? 'Xác nhận nội dung được phép gửi ra ngoài để chạy.' : 'Tên doanh nghiệp được gửi tới Firecrawl và mô hình ngôn ngữ. Tốn khoảng ' + credits + ' credit Firecrawl.'}</span>
      </p>
      {working?.stage && <Working stage={working.stage} />}
      {working?.error && <p className="bad" role="alert">{working.error}</p>}
    </div>
  )

  if (opening) return <Working stage="Đang mở báo cáo đã lưu" />
  if (!entry) {
    return (
      <div className="column">
        <h2 className="answer">{listed.length ? `Xem giá ${lower(item.name)} tác động ra sao tới ${listed.length} doanh nghiệp này.` : `Chưa có doanh nghiệp nào gắn với ${lower(item.name)}.`}</h2>
        <p className="support">{listed.length ? 'App tìm kết quả kinh doanh mới nhất, xếp loại từng doanh nghiệp và nêu điều cần kiểm tra khi cho vay.' : 'Thêm tên doanh nghiệp bạn muốn đánh giá.'}</p>
        {!state.provider && <NeedKey>Phần đánh giá do mô hình ngôn ngữ viết.</NeedKey>}
        {form}
      </div>
    )
  }

  const { report } = entry
  const cite = { onPick: setActive, active }
  return (
    <div className="split" style={{ '--rail': `${ui.rail}px` }}>
      <div className="column">
        <h2 className="answer">{report.headline}</h2>
        <p className="support">Độ tin cậy {report.confidence}. {report.confidence_reason}</p>
        <p className="tools">
          <span className="quiet">Viết lúc {moment(entry.time)}</span>
          <a className="soft" href={wordUrl('companies', item.id)} download><FileText size={16} />Xuất file Word</a>
          <button className="soft" aria-expanded={again} onClick={() => setAgain(!again)}>Đánh giá lại</button>
        </p>
        {(again || working) && form}
        {entry.warning && <p className="notice">{entry.warning} Báo cáo này thiếu nguồn từ web.</p>}
        {entry.skipped?.length > 0 && <p className="notice">Mô hình bỏ sót {entry.skipped.join(', ')}. Đánh giá lại với ít doanh nghiệp hơn.</p>}

        <div className="impacts">
          {Object.entries(IMPACT).map(([impact, title]) => {
            const mine = report.companies.filter((c) => c.impact === impact)
            return mine.length > 0 && (
              <section key={impact} data-impact={impact}>
                <h3>{title}<span>{mine.length}</span></h3>
                <ul>
                  {mine.map((c) => (
                    <li key={c.name}>
                      <div>
                        <b>{c.name}</b>
                        <label className="check"><input type="checkbox" checked={borrowers.includes(c.name)} onChange={(e) => toggle(borrowers, setBorrowers, c.name, e.target.checked)} />Đang vay</label>
                      </div>
                      <p>{c.text}<Cites numbers={c.sources} {...cite} /></p>
                      <p><small>Cần kiểm tra</small>{c.check}</p>
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}
          <p className="quiet">Dấu Đang vay chỉ hiện trên màn hình này. App không lưu, không gửi đi và không ghi vào file Word.</p>
        </div>

        {report.scenarios.length > 0 && (
          <section className="scenarios">
            <h3>Kịch bản</h3>
            <dl>{report.scenarios.map((s) => <div key={s.name}><dt>{upper(s.name)}</dt><dd>{s.trigger}</dd><dd>{s.effect}</dd></div>)}</dl>
          </section>
        )}
        <div className="pair">
          <Points title="Khi cho vay dưới 12 tháng" items={report.lending_short} cite={cite} />
          <Points title="Khi cho vay trên 12 tháng" items={report.lending_long} cite={cite} />
        </div>
        <Points title="Thực trạng ngành" items={report.industry} cite={cite} />
        <Points title="Triển vọng 1 đến 12 tháng" items={report.outlook} cite={cite} />
        <Points title="Doanh nghiệp đầu ngành" items={report.leaders} cite={cite} />
        <Points title="Rủi ro khác" items={report.risks} cite={cite} />
        {report.missing && <section className="points"><h3>Nguồn chưa nói tới</h3><p>{report.missing}</p></section>}
        <p className="quiet">Báo cáo do mô hình ngôn ngữ viết, chỉ để tham khảo. Kiểm tra lại số liệu ở bài gốc trước khi dùng cho hồ sơ tín dụng.</p>
        <Chat kind="companies" entry={entry} />
      </div>
      <Splitter label="Độ rộng cột nguồn" value={ui.rail} min={230} max={560} fallback={SIZES.rail} grow={-1} onChange={(rail) => remember({ rail })} />
      <aside className="rail"><Sources items={entry.sources} active={active} /></aside>
    </div>
  )
}
