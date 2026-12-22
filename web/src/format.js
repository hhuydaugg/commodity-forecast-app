// Số và ngày kiểu Việt Nam.

/** 1467 -> 1.467; 81.45 -> 81,45; 2.4749 -> 2,475. `like` giữ cùng số chữ số lẻ với một giá khác. */
export function num(x, like = x) {
  const size = Math.abs(like)
  const digits = size < 10 ? 3 : size < 1000 ? 2 : 0
  return x.toLocaleString('vi-VN', { minimumFractionDigits: digits, maximumFractionDigits: digits }).replace('-', '−')
}

export function pct(x, sign = false) {
  if (Math.abs(x) < 0.0005) return '0%'
  const text = Math.abs(x * 100).toLocaleString('vi-VN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  return `${x < 0 ? '−' : sign ? '+' : ''}${text}%`
}

export const billions = (x) => `${x.toLocaleString('vi-VN', { maximumFractionDigits: 3 })} tỷ đồng`

export const day = (iso) => iso.slice(0, 10).split('-').reverse().join('/')
export const moment = (iso) => `${iso.slice(11, 16)} ngày ${day(iso)}`
export const lower = (text) => text.charAt(0).toLowerCase() + text.slice(1)
export const upper = (text) => text.charAt(0).toUpperCase() + text.slice(1)

const BACK = { week: 7, month: 30, quarter: 91, year: 365, five: 1826 }
export const PERIODS = { week: '1 tuần', month: '1 tháng', quarter: '3 tháng', year: '1 năm', five: '5 năm' }

/** Phần chuỗi giá trong khoảng thời gian tính ngược từ ngày cuối. */
export function since(series, period) {
  const last = new Date(series.dates.at(-1))
  last.setDate(last.getDate() - BACK[period])
  const from = last.toISOString().slice(0, 10)
  const at = Math.max(0, series.dates.findIndex((d) => d >= from) - 1)
  return { dates: series.dates.slice(at), close: series.close.slice(at), volume: series.volume?.slice(at) }
}

export function change(series, period) {
  const part = since(series, period).close
  return part.at(-1) / part[0] - 1
}
