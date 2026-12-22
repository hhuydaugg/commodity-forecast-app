import { FolderOpen } from 'lucide-react'
import { useState } from 'react'
import { post, remove } from '#api'
import { useApp } from '../App.jsx'
import { KeyForm } from '../parts/basics.jsx'
import CustomerFile from '../parts/CustomerFile.jsx'

const LIGHT = 'Dự báo dùng ba mô hình nhẹ: Ridge, ElasticNet và LightGBM. Khi thử trên 4 năm qua, sai số giảm 2,2% so với cách đoán giá không đổi; có Chronos-3 thì giảm 2,7%.'
const CHRONOS = {
  ready: (g) => `Máy có card đồ hoạ ${g.name}, ${g.vram_gb} GB. Dự báo dùng thêm Chronos-3, mô hình tốt nhất trong các mô hình đã thử.`,
  off: () => `Bạn đang tắt Chronos-3. ${LIGHT}`,
  no_gpu: () => `Máy không có card đồ hoạ rời nên không chạy Chronos-3. ${LIGHT}`,
  weak_gpu: (g) => `Card ${g.name} có dưới 2 GB bộ nhớ nên không chạy được Chronos-3. ${LIGHT}`,
  failed: (g) => `Card ${g.name} gặp lỗi khi chạy Chronos-3. Cập nhật trình điều khiển của card rồi mở lại app. ${LIGHT}`,
  missing: () => `Bản cài này không kèm Chronos-3. ${LIGHT}`,
}

export default function Settings() {
  const { state, setState, loadMarket } = useApp()
  const { machine } = state
  const ready = state.providers.filter((p) => p.ready)
  const own = state.commodities.filter((c) => c.custom)
  const [target, setTarget] = useState(state.commodities[0].id)
  const [draft, setDraft] = useState(null)
  const [error, setError] = useState('')
  const saved = state.commodities.find((c) => c.id === target)?.own_companies ?? ''
  const act = async (call) => {
    setError('')
    try {
      setState(await call())
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div className="body">
      <div className="column settings">
        <h1 className="answer">Cài đặt</h1>
        {error && <p className="bad" role="alert">{error}</p>}
        <section>
          <h2>Khoá API</h2>
          <p>Bảng giá và dự báo không cần khoá. Tin tức và doanh nghiệp cần Firecrawl hoặc OpenAI để tìm bài, cùng một trong ba mô hình ngôn ngữ để viết báo cáo. Có cả Firecrawl và OpenAI thì app tìm bằng cả hai. Khoá được Windows mã hoá và chỉ lưu trên máy này.</p>
          <KeyForm name="FIRECRAWL_API_KEY" purpose="Tìm tin và đọc nội dung bài." />
          <KeyForm name="OPENAI_API_KEY" purpose="Viết báo cáo và tìm tin mới trên web. Có khoá này là đủ dùng." />
          <KeyForm name="GEMINI_API_KEY" purpose="Viết báo cáo, thường chậm hơn OpenAI." />
          <KeyForm name="QWEN_API_KEY" purpose="Viết báo cáo. App không thử được khoá này khi lưu." />
          {ready.length > 1 && (
            <label className="field">Mô hình đang dùng để viết báo cáo
              <select value={state.provider} onChange={(e) => act(() => post('/api/provider', { provider: e.target.value }))}>
                {ready.map((p) => <option key={p.id} value={p.id}>{p.label}, {p.model}</option>)}
              </select>
            </label>
          )}
        </section>
        <section>
          <h2>Máy này</h2>
          <p>{CHRONOS[machine.chronos](machine.gpu)}</p>
          {(machine.chronos === 'ready' || (machine.chronos === 'off' && machine.gpu)) && (
            <label className="check"><input type="checkbox" checked={machine.chronos === 'ready'} onChange={(e) => act(() => post('/api/chronos', { on: e.target.checked }))} />Dùng card đồ hoạ để dự báo</label>
          )}
          <p className="quiet">{machine.ram_gb} GB RAM, {machine.cpu_threads} luồng CPU. App chỉ dùng một phần CPU và không bao giờ chạy Chronos-3 trên CPU.</p>
        </section>
        <section>
          <h2>Mặt hàng bạn đã thêm</h2>
          {own.length === 0 ? <p className="quiet">Chưa có. Bấm Thêm mặt hàng ở cuối danh sách bên trái.</p> : (
            <ul className="plain">
              {own.map((c) => (
                <li key={c.id}>
                  <span><b>{c.name}</b> {c.yahoo}</span>
                  <button className="soft" onClick={() => act(async () => {
                    const next = await remove(`/api/commodities/${c.id}`)
                    loadMarket()
                    return next
                  })}>Xoá cùng báo cáo</button>
                </li>
              ))}
            </ul>
          )}
        </section>
        <CustomerFile />
        <section>
          <h2>Doanh nghiệp liên quan</h2>
          <p>Thêm doanh nghiệp vào danh mục có sẵn của từng mặt hàng.</p>
          <label className="field">Mặt hàng
            <select value={target} onChange={(e) => { setTarget(e.target.value); setDraft(null) }}>
              {state.commodities.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </label>
          <label className="field">Mỗi dòng một doanh nghiệp
            <textarea rows="4" value={draft ?? saved} onChange={(e) => setDraft(e.target.value)} />
          </label>
          <button className="soft" disabled={draft === null || draft === saved} onClick={() => act(async () => {
            const next = await post(`/api/companies-list/${target}`, { text: draft })
            setDraft(null)
            return next
          })}>Lưu danh sách</button>
        </section>
        <section>
          <h2>Dữ liệu của bạn</h2>
          <p>Báo cáo, hỏi đáp, file giá và lựa chọn nằm trong thư mục này. Gỡ app thì thư mục vẫn còn.</p>
          <p className="path">{machine.folder}</p>
          <button className="soft" onClick={() => post('/api/folder').catch((e) => setError(e.message))}><FolderOpen size={16} />Mở thư mục</button>
        </section>
        <p className="quiet">Phiên bản {state.version}</p>
      </div>
    </div>
  )
}
