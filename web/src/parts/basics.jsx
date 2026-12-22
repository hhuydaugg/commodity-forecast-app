import { Paperclip, X } from 'lucide-react'
import { useId, useRef, useState } from 'react'
import { useApp } from '../App.jsx'
import { post } from '#api'

export function Choice({ label, options, value, onChange }) {
  const name = useId()
  return (
    <fieldset className="choice">
      <legend>{label}</legend>
      {Object.entries(options).map(([id, text]) => (
        <label key={id}>
          <input type="radio" name={name} checked={value === id} onChange={() => onChange(id)} />
          <span>{text}</span>
        </label>
      ))}
    </fieldset>
  )
}

const USD_PER_SEARCH = 0.07 // đo 12/2026 với gpt-6.1-terra: ba lượt tìm và khoảng 30.000 token

/** Chi phí tìm web của một lần chạy, theo các khoá đang có. Rỗng nếu chưa có khoá tìm nào. */
export function searchCost(keys, credits, searches) {
  return [
    keys.FIRECRAWL_API_KEY.set && `${credits} credit Firecrawl`,
    keys.OPENAI_API_KEY.set && `${(searches * USD_PER_SEARCH).toLocaleString('vi-VN', { maximumFractionDigits: 2 })} USD OpenAI`,
  ].filter(Boolean).join(' và ')
}

export function Working({ stage }) {
  return <p className="working" role="status"><i aria-hidden="true" />{stage}…</p>
}

export function Cites({ numbers, onPick, active }) {
  if (!numbers.length) return <span className="inferred"> Suy luận, không có nguồn trực tiếp.</span>
  return numbers.map((n) => (
    <button key={n} className="cite" aria-label={`Xem nguồn ${n}`} aria-pressed={active === n} onClick={() => onPick(n)}>{n}</button>
  ))
}

export function Points({ title, items, cite }) {
  if (!items.length) return null
  return (
    <section className="points">
      <h3>{title}</h3>
      <ul>{items.map((p) => <li key={p.text}>{p.text}<Cites numbers={p.sources} {...cite} /></li>)}</ul>
    </section>
  )
}

/** Nguồn được đánh số. Bấm số trong bài thì nguồn tương ứng được tô và cuộn tới. */
export function Sources({ items, active }) {
  return (
    <section className="sources">
      <h3>Nguồn</h3>
      {items.length === 0 && <p className="quiet">Không có nguồn web nào.</p>}
      <ol>
        {items.map((s, i) => (
          <li key={s.url} data-active={active === i + 1 || undefined} ref={(el) => { if (el && active === i + 1) el.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }}>
            <a href={s.url} target="_blank" rel="noopener noreferrer">{s.title}</a>
            <small>{[s.source, s.date].filter(Boolean).join(', ')}</small>
          </li>
        ))}
      </ol>
    </section>
  )
}

export const EMPTY_ATTACHMENTS = { pdf: null, note: '', consent: false }

/** Tài liệu gửi kèm. Có nội dung thì phải xác nhận được phép gửi ra ngoài. */
export function Attachments({ value, onChange }) {
  const { state } = useApp()
  const input = useRef(null)
  const provider = state.providers.find((p) => p.id === state.provider)?.label ?? 'mô hình ngôn ngữ'
  const filled = value.pdf || value.note.trim()
  return (
    <details className="attach" open={filled ? true : undefined}>
      <summary><Paperclip size={16} />Thêm báo cáo PDF hoặc ghi chú</summary>
      <div>
        <input ref={input} type="file" accept="application/pdf" hidden onChange={(e) => onChange({ ...value, pdf: e.target.files[0] ?? null })} />
        <p className="file">
          <button type="button" className="soft" onClick={() => input.current.click()}>Chọn file PDF</button>
          {value.pdf && <>{value.pdf.name}<button type="button" className="icon" aria-label="Bỏ file PDF" onClick={() => { input.current.value = ''; onChange({ ...value, pdf: null }) }}><X size={16} /></button></>}
        </p>
        <label className="field">Ghi chú
          <textarea rows="3" value={value.note} onChange={(e) => onChange({ ...value, note: e.target.value })} placeholder="Ví dụ: nhà máy A vừa thông báo tăng giá bán 5% từ tháng sau" />
        </label>
        {filled && (
          <label className="consent">
            <input type="checkbox" checked={value.consent} onChange={(e) => onChange({ ...value, consent: e.target.checked })} />
            <span><b>Nội dung này được phép gửi ra ngoài.</b> PDF và ghi chú sẽ được gửi tới {provider} để phân tích. Đừng đưa tài liệu nội bộ hoặc thông tin khách hàng.</span>
          </label>
        )}
      </div>
    </details>
  )
}

export function withAttachments(form, { pdf, note, consent }) {
  if (pdf) form.append('pdf', pdf)
  form.append('note', note)
  form.append('consent', consent)
  return form
}

const GET_KEY = {
  OPENAI_API_KEY: 'https://platform.openai.com/api-keys',
  GEMINI_API_KEY: 'https://aistudio.google.com/apikey',
  FIRECRAWL_API_KEY: 'https://www.firecrawl.dev/app/api-keys',
}

export function KeyForm({ name, purpose }) {
  const { state, setState } = useApp()
  const { label, set } = state.keys[name]
  const [value, setValue] = useState('')
  const [status, setStatus] = useState({})
  const save = async (next) => {
    setStatus({ busy: true })
    try {
      setState(await post(`/api/keys/${name}`, { value: next }))
      setValue('')
      setStatus({ done: next ? 'Đã lưu và dùng được.' : 'Đã xoá.' })
    } catch (e) {
      setStatus({ error: e.message })
    }
  }
  return (
    <form className="key" onSubmit={(e) => { e.preventDefault(); if (value.trim()) save(value) }}>
      <div>
        <b>{label}</b>
        <p>{purpose} {GET_KEY[name] && <a href={GET_KEY[name]} target="_blank" rel="noopener noreferrer">Lấy khoá {label}</a>}</p>
      </div>
      <div className="key-input">
        <input type="password" autoComplete="off" spellCheck="false" aria-label={`Khoá ${label}`} value={value} onChange={(e) => setValue(e.target.value)} placeholder={set ? 'Đã có khoá. Dán khoá mới để thay' : 'Dán khoá vào đây'} />
        <button className="solid" disabled={!value.trim() || status.busy}>{status.busy ? 'Đang thử khoá…' : 'Lưu khoá'}</button>
        {set && !value && <button type="button" className="soft" onClick={() => save('')} disabled={status.busy}>Xoá khoá</button>}
      </div>
      {(status.error || status.done) && <p className={status.error ? 'bad' : 'good'} role="status">{status.error || status.done}</p>}
    </form>
  )
}

/** Hiện ở chỗ cần mô hình ngôn ngữ mà máy chưa có khoá nào. */
export function NeedKey({ children }) {
  return (
    <section className="need-key">
      <h3>Cần một khoá mô hình ngôn ngữ</h3>
      <p>{children} Khoá được mã hoá và chỉ lưu trên máy này.</p>
      <KeyForm name="OPENAI_API_KEY" purpose="Trả lời nhanh, khoảng một phút mỗi báo cáo." />
      <KeyForm name="GEMINI_API_KEY" purpose="Dùng thay cho OpenAI, thường chậm hơn." />
    </section>
  )
}
