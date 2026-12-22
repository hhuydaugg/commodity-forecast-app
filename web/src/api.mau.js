// Dữ liệu mẫu tự sinh, thay cho phần lõi khi xem giao diện riêng (Figma Make). Mọi con số ở đây đều là giả.

const NAMES = {
  steel: ['Thép HRC', 'USD/short ton', 1410], crude_oil: ['Dầu (dầu thô)', 'USD/thùng', 81], gas: ['Xăng RBOB', 'USD/gallon', 2.47],
  pork: ['Thịt heo', 'cent/lb', 59], coffee: ['Cà phê Robusta', 'cent/lb', 286], rubber: ['Cao su', '', 0], pvc: ['Nhựa (PVC)', '', 0],
  urea: ['Phân bón (UREA)', 'USD/short ton', 396], milk: ['Sữa (nguyên liệu)', 'USD/cwt', 17], corn: ['Ngô', 'cent/giạ', 448],
  sugar: ['Đường', 'cent/lb', 17.5], cotton: ['Cotton', 'cent/lb', 89.6],
}
const HORIZONS = { 5: '1 tuần', 10: '2 tuần', 20: '1 tháng', 60: '3 tháng' }
const MODELS = ['Kết hợp', 'Chronos-3', 'Ridge cả rổ', 'ElasticNet', 'LightGBM', 'Giữ nguyên giá']
const REASONS = ['Mùa vụ', 'Chronos-3 đọc diễn biến giá', 'Đà giá 10–63 ngày', 'Giá cao hay thấp so với quá khứ', 'Xu hướng nền dài hạn', 'Mức biến động', 'Đà giá 1–5 ngày', 'Đà chung của cả rổ hàng hoá']

function random(seed) {
  let a = [...seed].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7)
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}
const normal = (next) => Math.sqrt(-2 * Math.log(next() || 0.5)) * Math.cos(2 * Math.PI * next())
const iso = (d) => d.toISOString().slice(0, 10)

function weekdays(count, step) {
  const out = []
  const d = new Date(Date.UTC(2026, 11, 21))
  if (step > 0) d.setUTCDate(d.getUTCDate() + 1)
  while (out.length < count) {
    if (d.getUTCDay() % 6) out.push(iso(d))
    d.setUTCDate(d.getUTCDate() + step)
  }
  return step > 0 ? out : out.reverse()
}

const market = {}
for (const [id, [, , last]] of Object.entries(NAMES)) {
  if (!last) continue
  const next = random(id)
  const close = [last]
  for (let i = 1; i < 1300; i++) close.push(close[i - 1] / Math.exp(0.014 * normal(next)))
  market[id] = { dates: weekdays(1300, -1), close: close.reverse(), volume: close.map(() => Math.round(2000 + 9000 * next())) }
}

function forecast(id) {
  const { dates, close } = market[id]
  const next = random(`${id}-du-bao`)
  const last = close.at(-1)
  const drift = (next() - 0.4) * 0.05
  const band = (width, sign) => Array.from({ length: 60 }, (_, i) => last * Math.exp((drift * (i + 1)) / 60 + sign * width * 0.014 * Math.sqrt(i + 1)))
  const horizons = {}
  for (const h of Object.keys(HORIZONS).map(Number)) {
    const at = Array.from({ length: 200 }, (_, i) => 1299 - 5 * (199 - i))
    horizons[h] = {
      reasons: REASONS.map((label) => [label, (next() - 0.45) * 0.02]).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])),
      dates: at.map((t) => dates[t]),
      actual: at.map((t) => close[t]),
      models: Object.fromEntries(MODELS.map((m, i) => [m, {
        mape: 0.012 * Math.sqrt(h) + i * 0.001, skill: i === 5 ? 0 : 0.06 - i * 0.02, verdict: i < 2 && id !== 'coffee' ? 'better' : 'tie',
        hit_rate: i === 5 ? null : 0.62 - i * 0.03, n: 200, coverage: { 80: 0.8, 95: 0.95 },
        predicted: at.map((t) => close[t - h] * Math.exp(0.004 * normal(next))),
      }])),
    }
  }
  return {
    last_date: dates.at(-1), last_price: last, models: MODELS, main: MODELS[0], baseline: MODELS[5], horizons, dates: weekdays(60, 1),
    paths: Object.fromEntries(MODELS.map((m) => [m, { mid: band(0, 1), 80: [band(1.28, -1), band(1.28, 1)], 95: [band(1.96, -1), band(1.96, 1)] }])),
  }
}

const sources = ['Báo mẫu A: sản lượng tăng trong quý IV', 'Báo mẫu B: tồn kho tại cảng giảm', 'Báo mẫu C: nhu cầu trước Tết'].map((title, i) => (
  { title, url: `https://example.com/bai-${i + 1}`, source: `bao-mau-${i + 1}.vn`, date: '20/12/2026' }))
const point = (text, ...numbers) => ({ text, sources: numbers })
const news = {
  headline: 'Tin mẫu: nhu cầu cuối năm giữ giá, nhưng nguồn cung mới có thể kéo giá xuống.', direction: 'giảm', confidence: 'thấp',
  confidence_reason: 'Đây là dữ liệu mẫu để xem giao diện.',
  drivers: [{ ...point('Nhu cầu trước Tết tăng so với tháng trước.', 3), effect: 'tăng' }, { ...point('Tồn kho tại cảng giảm hai tuần liên tiếp.', 2), effect: 'tăng' }, { ...point('Sản lượng quý IV cao hơn cùng kỳ.', 1), effect: 'giảm' }],
  vietnam: [point('Lượng hàng về các kho phía Nam tăng nhẹ trong tuần.', 1), point('Giá trong nước đi sau giá thế giới khoảng một tuần.')],
  world: [point('Giá trên sàn quốc tế dao động hẹp trong bảy phiên.', 2)], outlook: [], watch: ['Số liệu xuất nhập khẩu tháng 12', 'Tồn kho cuối quý'], missing: 'Chi phí sản xuất của từng nhà máy.',
}
const COMPANIES = ['Doanh nghiệp mẫu A', 'Doanh nghiệp mẫu B', 'Doanh nghiệp mẫu C', 'Doanh nghiệp mẫu D']
const companies = {
  headline: 'Báo cáo mẫu: giá tăng lợi cho bên bán, gây áp lực cho bên mua nguyên liệu.', confidence: 'trung bình', confidence_reason: 'Đây là dữ liệu mẫu để xem giao diện.',
  companies: COMPANIES.map((name, i) => ({ name, impact: ['rủi ro', 'cần theo dõi', 'cần theo dõi', 'hưởng lợi'][i], ...point(i % 2 ? 'Mua phần lớn nguyên liệu theo giá thị trường.' : 'Bán theo hợp đồng giá cố định, tồn kho cao cuối quý.', i % 3 + 1), check: 'Hợp đồng mua bán, tuổi tồn kho và khả năng chuyển giá.' })),
  scenarios: [['tích cực', 'Giá tăng vừa phải.', 'Biên lợi nhuận bên bán cải thiện.'], ['cơ sở', 'Giá đi ngang.', 'Tác động không đáng kể.'], ['tiêu cực', 'Giá giảm mạnh khi tồn kho cao.', 'Rủi ro giảm giá trị hàng tồn.']].map(([name, trigger, effect]) => ({ name, trigger, effect })),
  lending_short: [point('Kiểm tra vòng quay hàng tồn kho và kỳ thu tiền.')], lending_long: [point('Thử khả năng trả nợ khi giá đổi 20 đến 30%.')],
  industry: [point('Sản lượng cả năm tăng so với năm trước.', 1)], outlook: [], leaders: [], risks: [point('Tỷ giá ảnh hưởng tới chi phí nhập khẩu.', 2)], missing: '',
}
const entry = (report) => ({ report, sources, warning: '', error: '', skipped: [], time: '2026-12-22T09:00', chat: [] })

const state = {
  version: 'bản xem thử, dữ liệu mẫu',
  commodities: Object.entries(NAMES).map(([id, [name, unit]]) => ({
    id, name, unit, contract: 'Giá mẫu tự sinh', yahoo: market[id] ? 'MAU' : null, custom: false, uploaded: false, own_companies: '', customers: [],
    industries: [{ nganh: 'Ngành mẫu', doanh_nghiep: COMPANIES }],
  })),
  customers: { count: 0, time: null },
  horizons: HORIZONS,
  keys: Object.fromEntries([['OPENAI_API_KEY', 'OpenAI'], ['GEMINI_API_KEY', 'Google Gemini'], ['QWEN_API_KEY', 'Qwen'], ['FIRECRAWL_API_KEY', 'Firecrawl']].map(([k, label]) => [k, { label, set: true }])),
  providers: [{ id: 'openai', label: 'OpenAI', model: 'mẫu', ready: true }], provider: 'openai',
  saved: { news: { coffee: '2026-12-22T09:00' }, companies: { coffee: '2026-12-22T09:00' } },
  machine: { cpu_threads: 8, ram_gb: 16, gpu: null, chronos: 'no_gpu', folder: 'D:\\GiaHangHoa\\du-lieu' }, ui: {},
}

const wait = (ms) => new Promise((done) => setTimeout(done, ms))

export async function get(url) {
  if (url.startsWith('/api/market')) return market
  if (url.startsWith('/api/report/news')) return entry(news)
  if (url.startsWith('/api/report/companies')) return entry(companies)
  return state
}
export async function post(url) {
  if (url === '/api/ui') return {}
  await wait(400)
  throw new Error('Bản xem thử dùng dữ liệu mẫu nên không lưu được.')
}
export const remove = post
export async function job(url, body, onStage) {
  if (url.startsWith('/api/chat')) throw new Error('Bản xem thử dùng dữ liệu mẫu nên không trả lời được.')
  for (const stage of url.startsWith('/api/forecast') ? ['Đang huấn luyện và chạy thử trên 4 năm qua, 40%'] : ['Đang tìm tin', 'Đang viết tóm tắt']) {
    onStage(stage)
    await wait(900)
  }
  if (url.startsWith('/api/forecast')) return forecast(url.split('/').at(-1))
  return entry(url.startsWith('/api/news') ? news : companies)
}
export const templateUrl = '#'
export const wordUrl = () => '#'
