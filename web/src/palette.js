// Màu lấy từ chính mặt hàng: `wash` là khung cửa sổ, `ink` là đường dự báo, chữ nhấn và nút đang chọn.
const COLORS = {
  steel: ['#d6e1ea', '#2f5877'],
  crude_oil: ['#e4dcd2', '#4a3728'],
  gas: ['#fadfb4', '#9a4a07'],
  pork: ['#f8d9e0', '#a83a5c'],
  coffee: ['#ead8c4', '#6f421f'],
  rubber: ['#d4e8da', '#256046'],
  pvc: ['#cdeaea', '#0d666e'],
  urea: ['#d7e3f8', '#2d5cab'],
  milk: ['#e2e4f6', '#4a55a0'],
  corn: ['#fae9a6', '#7d5b00'],
  sugar: ['#e2edc6', '#4f6a15'],
  cotton: ['#e7e1f1', '#66508d'],
}
const OTHER = ['#dfe4e8', '#43515d']

export const paletteOf = (cid) => {
  const [wash, ink] = COLORS[cid] ?? OTHER
  return { '--wash': wash, '--pigment': ink }
}
export const inkOf = (cid) => (COLORS[cid] ?? OTHER)[1]
export { COLORS, OTHER }
