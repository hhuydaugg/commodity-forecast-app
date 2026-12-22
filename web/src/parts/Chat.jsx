import { useState } from 'react'
import { useApp } from '../App.jsx'
import { Working } from './basics.jsx'

export default function Chat({ kind, entry }) {
  const { item, state, run, jobs, setResult } = useApp()
  const [question, setQuestion] = useState('')
  const [web, setWeb] = useState(false)
  const key = `chat-${kind}-${item.id}`
  const working = jobs[key]
  const ask = async (e) => {
    e.preventDefault()
    if (!question.trim() || working?.stage) return
    const chat = await run(key, `/api/chat/${kind}/${item.id}`, { question, web })
    if (chat) {
      setResult(`${kind}-${item.id}`, { ...entry, chat })
      setQuestion('')
    }
  }
  return (
    <section className="chat">
      <h3>Hỏi thêm về báo cáo này</h3>
      {entry.chat.map((turn, i) => (
        <div key={i} className={turn.role}>
          {turn.text.split(/\n+/).map((p, j) => <p key={j}>{p}</p>)}
          {turn.found?.length > 0 && <p className="quiet">Tìm thêm từ {turn.found.map((s, j) => <span key={s.url}>{j > 0 && ', '}<a href={s.url} target="_blank" rel="noopener noreferrer">{s.source}</a></span>)}</p>}
        </div>
      ))}
      {working?.stage && <Working stage={working.stage} />}
      {working?.error && <p className="bad" role="alert">{working.error}</p>}
      <form onSubmit={ask}>
        <input value={question} onChange={(e) => setQuestion(e.target.value)} aria-label="Câu hỏi" placeholder="Ví dụ: giá tăng 10% thì nhóm nào chịu thiệt nhất?" />
        <button className="solid" disabled={!question.trim() || Boolean(working?.stage)}>Gửi câu hỏi</button>
      </form>
      <label className="check"><input type="checkbox" checked={web} onChange={(e) => setWeb(e.target.checked)} />Tìm thêm trên web, tốn {state.keys.FIRECRAWL_API_KEY.set || !state.keys.OPENAI_API_KEY.set ? 'tối đa 7 credit Firecrawl' : 'khoảng 0,07 USD OpenAI'}</label>
    </section>
  )
}
