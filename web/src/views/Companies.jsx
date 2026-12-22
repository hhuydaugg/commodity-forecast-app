import { FileText, Upload, X } from 'lucide-react'
import { useState } from 'react'
import { wordUrl } from '#api'
import { SIZES, useApp } from '../App.jsx'
import { billions, lower, moment, upper } from '../format.js'
import { Attachments, Cites, EMPTY_ATTACHMENTS, NeedKey, Points, searchCost, Sources, withAttachments, Working } from '../parts/basics.jsx'
import Chat from '../parts/Chat.jsx'
import Splitter from '../parts/Splitter.jsx'
import { useSaved } from './News.jsx'

const SEARCHED = 15 // app chỉ tìm thông tin trên web cho bấy nhiêu doanh nghiệp mỗi lần, xem MAX_COMPANY_SEARCHES
const IMPACT = { 'rủi ro': 'Rủi ro', 'cần theo dõi': 'Cần theo dõi', 'hưởng lợi': 'Hưởng lợi' }

export default function Companies() {
  const { item, state, jobs, run, ui, remember, setView } = useApp()
  const [key, entry, opening] = useSaved('companies')
  const listed = [...new Set(item.industries.flatMap((i) => i.doanh_nghiep))]
  const [added, setAdded] = useState([])
  const [off, setOff] = useState([])
  const [name, setName] = useState('')
  const [borrowers, setBorrowers] = useState([])
  const [own, setOwn] = useState([])
  const [ownConsent, setOwnConsent] = useState(false)
  const [attached, setAttached] = useState(EMPTY_ATTACHMENTS)
  const [again, setAgain] = useState(false)
  const [active, setActive] = useState(null)
  const working = jobs[key]
  const chosen = [...listed, ...added].filter((n) => !off.includes(n) && !own.includes(n))
  const total = own.length + chosen.length
  const everyone = new Set([...item.customers.map((c) => c.name), ...listed]).size
  const customerOf = (name) => item.customers.find((c) => c.name.toLowerCase() === name.trim().toLowerCase())
  const debtOf = (name) => customerOf(name)?.debt ?? -1
  const provider = state.providers.find((p) => p.id === state.provider)?.label ?? 'mô hình ngôn ngữ'
  const blocked = own.length > 0 && !ownConsent
    ? 'Xác nhận tên khách hàng được phép gửi ra ngoài để chạy.'
    : (attached.pdf || attached.note.trim()) && !attached.consent && 'Xác nhận nội dung được phép gửi ra ngoài để chạy.'
  // Mỗi lượt tìm ba tên, cộng một lượt về ngành. Không có khoá OpenAI thì Firecrawl tìm thêm tin mới cho từng nhóm.
  const groups = Math.min(SEARCHED / 3, Math.ceil(total / 3))
  const cost = searchCost(state.keys, (groups + 1 + (state.keys.OPENAI_API_KEY.set ? 0 : groups)) * 6, groups + 1)
  const services = [...new Set([state.keys.FIRECRAWL_API_KEY.set && 'Firecrawl', state.keys.OPENAI_API_KEY.set && 'OpenAI', provider])].filter(Boolean)
  const recipients = services.length > 1 ? `${services.slice(0, -1).join(', ')} và ${services.at(-1)}` : services[0]
  const toggle = (list, set, value, on) => set(on ? [...list, value] : list.filter((v) => v !== value))

  const start = async () => {
    const form = new FormData()
    form.append('chosen', JSON.stringify(chosen))
    form.append('own', JSON.stringify(own))
    form.append('own_consent', ownConsent)
    if (await run(key, `/api/companies/${item.id}`, withAttachments(form, attached))) {
      setAgain(false)
      setAttached(EMPTY_ATTACHMENTS)
      setOwnConsent(false)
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
      {item.customers.length > 0 ? (
        <fieldset className="customers">
          <legend>Khách hàng của bạn</legend>
          <ul>
            {item.customers.map((c) => (
              <li key={c.name}>
                <label className="check">
                  <input type="checkbox" checked={own.includes(c.name)} onChange={(e) => { toggle(own, setOwn, c.name, e.target.checked); setOwnConsent(false) }} />
                  <span>{c.name}<small>{[c.role, c.industry].filter(Boolean).join(', ')}</small></span>
                </label>
                {c.debt !== null && <span>{billions(c.debt)}</span>}
              </li>
            ))}
          </ul>
          {own.length > 0 && (
            <label className="consent">
              <input type="checkbox" checked={ownConsent} onChange={(e) => setOwnConsent(e.target.checked)} />
              <span><b>Tên {own.length} khách hàng này được phép gửi ra ngoài.</b> App gửi tên, ngành và vai trò mua bán tới {recipients}. Dư nợ và mã số thuế ở lại trên máy.</span>
            </label>
          )}
        </fieldset>
      ) : (
        <p className="tools"><button className="soft" onClick={() => setView('settings')}><Upload size={16} />Nhập khách hàng từ file</button></p>
      )}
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
        <button className="solid" onClick={start} disabled={Boolean(working?.stage || blocked) || !total || !state.provider}>Đánh giá {total} doanh nghiệp</button>
        <span className="quiet">{blocked || `Tên doanh nghiệp được gửi tới ${recipients}. ${cost ? `Tìm thông tin tốn khoảng ${cost}.` : 'Chưa có khoá Firecrawl hoặc OpenAI nên không tìm được thông tin trên web.'}`}</span>
      </p>
      {total > SEARCHED && <p className="notice">Bạn chọn {total} doanh nghiệp, app chỉ tìm thông tin trên web cho {SEARCHED} doanh nghiệp đầu{own.length > 0 && ', ưu tiên khách hàng của bạn'}. Bỏ bớt để doanh nghiệp nào cũng có nguồn.</p>}
      {working?.stage && <Working stage={working.stage} />}
      {working?.error && <p className="bad" role="alert">{working.error}</p>}
    </div>
  )

  if (opening) return <Working stage="Đang mở báo cáo đã lưu" />
  if (!entry) {
    return (
      <div className="column">
        <h2 className="answer">{everyone ? `Xem giá ${lower(item.name)} tác động ra sao tới ${everyone} doanh nghiệp này.` : `Chưa có doanh nghiệp nào gắn với ${lower(item.name)}.`}</h2>
        <p className="support">{everyone ? 'App tìm kết quả kinh doanh và tin mới nhất, xếp loại từng doanh nghiệp và nêu điều cần kiểm tra khi cho vay.' : 'Thêm tên doanh nghiệp bạn muốn đánh giá.'}</p>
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
        {entry.warning && <p className="notice">{entry.warning}</p>}
        {entry.skipped?.length > 0 && <p className="notice">Mô hình bỏ sót {entry.skipped.join(', ')}. Đánh giá lại với ít doanh nghiệp hơn.</p>}

        <div className="impacts">
          {Object.entries(IMPACT).map(([impact, title]) => {
            const mine = report.companies.filter((c) => c.impact === impact).sort((a, b) => debtOf(b.name) - debtOf(a.name))
            return mine.length > 0 && (
              <section key={impact} data-impact={impact}>
                <h3>{title}<span>{mine.length}</span></h3>
                <ul>
                  {mine.map((c) => (
                    <li key={c.name}>
                      <div>
                        <b>{c.name}</b>
                        {debtOf(c.name) >= 0 && <small>Dư nợ {billions(debtOf(c.name))}</small>}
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
          <p className="quiet">Dấu Đang vay và dư nợ chỉ hiện trên màn hình này. App không gửi đi và không ghi vào file Word.</p>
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
