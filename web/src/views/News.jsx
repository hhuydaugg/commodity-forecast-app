import { FileText } from 'lucide-react'
import { useEffect, useState } from 'react'
import { get, wordUrl } from '#api'
import { SIZES, useApp } from '../App.jsx'
import { lower, moment } from '../format.js'
import { Attachments, Choice, Cites, EMPTY_ATTACHMENTS, NeedKey, Points, searchCost, Sources, withAttachments, Working } from '../parts/basics.jsx'
import Chat from '../parts/Chat.jsx'
import Splitter from '../parts/Splitter.jsx'

const DAYS = { 7: '7 ngày qua', 30: '30 ngày qua' }
const DRIVERS = { tăng: 'Đẩy giá tăng', giảm: 'Đẩy giá giảm', 'chưa rõ': 'Chưa rõ hướng' }

/** Mở báo cáo đã lưu nếu có. Trả về [khoá, báo cáo, đang mở hay không]. */
export function useSaved(kind) {
  const { item, state, results, setResult } = useApp()
  const key = `${kind}-${item.id}`
  const has = Boolean(state.saved[kind][item.id])
  useEffect(() => {
    if (has && !results[key]) get(`/api/report/${kind}/${item.id}`).then((entry) => setResult(key, entry)).catch(() => {})
  }, [has, key, kind, item.id, results, setResult])
  return [key, results[key], has && !results[key]]
}

export default function News() {
  const { item, state, jobs, run, ui, remember } = useApp()
  const [key, entry, opening] = useSaved('news')
  const [days, setDays] = useState('7')
  const [scope, setScope] = useState({ vietnam: true, world: true })
  const [attached, setAttached] = useState(EMPTY_ATTACHMENTS)
  const [again, setAgain] = useState(false)
  const [active, setActive] = useState(null)
  const working = jobs[key]
  const report = entry?.report
  const cost = searchCost(state.keys, (scope.vietnam && scope.world) ? 25 : 15, scope.vietnam + scope.world)
  const blocked = Boolean(attached.pdf || attached.note.trim()) && !attached.consent

  const start = async (e) => {
    e.preventDefault()
    const form = new FormData()
    form.append('days', days)
    form.append('vietnam', scope.vietnam)
    form.append('world', scope.world)
    if (await run(key, `/api/news/${item.id}`, withAttachments(form, attached))) {
      setAgain(false)
      setAttached(EMPTY_ATTACHMENTS)
    }
  }

  const form = (
    <form className="ask" onSubmit={start}>
      <div className="controls">
        <Choice label="Đăng trong" options={DAYS} value={days} onChange={setDays} />
        <fieldset className="choice">
          <legend>Nguồn</legend>
          {[['vietnam', 'Việt Nam'], ['world', 'Quốc tế']].map(([id, label]) => (
            <label key={id}><input type="checkbox" checked={scope[id]} onChange={(e) => setScope({ ...scope, [id]: e.target.checked })} /><span>{label}</span></label>
          ))}
        </fieldset>
      </div>
      <Attachments value={attached} onChange={setAttached} />
      <p className="go">
        <button className="solid" disabled={Boolean(working?.stage) || !(scope.vietnam || scope.world) || blocked}>Tìm và tóm tắt tin</button>
        <span className="quiet">{blocked ? 'Xác nhận nội dung được phép gửi ra ngoài để chạy.' : cost ? `Tìm tin tốn khoảng ${cost}.` : 'Chưa có khoá Firecrawl hoặc OpenAI nên chỉ lấy được tiêu đề từ Google News.'}</span>
      </p>
      {working?.stage && <Working stage={working.stage} />}
      {working?.error && <p className="bad" role="alert">{working.error}</p>}
    </form>
  )

  if (opening) return <Working stage="Đang mở báo cáo đã lưu" />
  if (!entry) {
    return (
      <div className="column">
        <h2 className="answer">Đọc tin mới về {lower(item.name)} và tóm tắt điều gì đang đẩy giá.</h2>
        <p className="support">App tìm tin trên báo Việt Nam và quốc tế, rồi viết tóm tắt. Mỗi ý đều ghi số nguồn để bạn mở bài gốc.</p>
        {form}
        {!state.provider && <NeedKey>Chưa có khoá thì app vẫn tìm tin, nhưng không viết được tóm tắt.</NeedKey>}
      </div>
    )
  }

  const cite = { onPick: setActive, active }
  return (
    <div className="split" style={{ '--rail': `${ui.rail}px` }}>
      <div className="column">
        <h2 className="answer">{report ? report.headline : `Tìm được ${entry.sources.length} tin về ${lower(item.name)}.`}</h2>
        {report && <p className="support">Tin nghiêng về hướng giá <b className={{ tăng: 'up', giảm: 'down' }[report.direction]}>{report.direction}</b>, độ tin cậy {report.confidence}. {report.confidence_reason}</p>}
        <p className="tools">
          <span className="quiet">Viết lúc {moment(entry.time)}</span>
          {report && <a className="soft" href={wordUrl('news', item.id)} download><FileText size={16} />Xuất file Word</a>}
          <button className="soft" aria-expanded={again} onClick={() => setAgain(!again)}>Tìm tin mới</button>
        </p>
        {(again || working) && form}
        {entry.warning && <p className="notice">{entry.warning}</p>}
        {entry.error && <p className="bad">{entry.error}</p>}
        {!report && !state.provider && <NeedKey>Thêm khoá rồi bấm Tìm tin mới để có phần tóm tắt.</NeedKey>}

        {report && (
          <>
            <div className="forces">
              {Object.entries(DRIVERS).map(([effect, title]) => {
                const mine = report.drivers.filter((d) => d.effect === effect)
                return mine.length > 0 && (
                  <section key={effect} data-effect={effect}>
                    <h3>{title}</h3>
                    <ul>{mine.map((d) => <li key={d.text}>{d.text}<Cites numbers={d.sources} {...cite} /></li>)}</ul>
                  </section>
                )
              })}
            </div>
            <Points title="Cung cầu tại Việt Nam" items={report.vietnam} cite={cite} />
            <Points title="Cung cầu thế giới" items={report.world} cite={cite} />
            <Points title="Nhận định của các tổ chức" items={report.outlook} cite={cite} />
            {report.watch.length > 0 && <section className="points"><h3>Cần theo dõi</h3><ul>{report.watch.map((w) => <li key={w}>{w}</li>)}</ul></section>}
            {report.missing && <section className="points"><h3>Nguồn chưa nói tới</h3><p>{report.missing}</p></section>}
            <p className="quiet">Báo cáo do mô hình ngôn ngữ viết. Kiểm tra lại số liệu ở bài gốc trước khi dùng.</p>
            <Chat kind="news" entry={entry} />
          </>
        )}
      </div>
      <Splitter label="Độ rộng cột nguồn" value={ui.rail} min={230} max={560} fallback={SIZES.rail} grow={-1} onChange={(rail) => remember({ rail })} />
      <aside className="rail"><Sources items={entry.sources} active={active} /></aside>
    </div>
  )
}
