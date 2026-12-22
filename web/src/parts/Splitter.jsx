import { useRef } from 'react'

/**
 * Thanh kéo giữa hai khung. Kéo chuột, dùng phím mũi tên, hoặc nhấp đúp để về mặc định.
 * `grow` là hướng kéo làm khung to ra: 1 là sang phải hoặc xuống dưới, -1 là ngược lại.
 */
export default function Splitter({ label, value, min, max, fallback, grow = 1, vertical = false, onChange }) {
  const start = useRef(null)
  const clamp = (v) => Math.round(Math.min(max, Math.max(min, v)))
  const at = (e) => (vertical ? e.clientY : e.clientX)

  return (
    <div
      className={`splitter ${vertical ? 'is-row' : 'is-column'}`}
      role="separator"
      tabIndex={0}
      aria-label={label}
      aria-orientation={vertical ? 'horizontal' : 'vertical'}
      aria-valuenow={value}
      aria-valuemin={min}
      aria-valuemax={max}
      title="Kéo để đổi kích thước, nhấp đúp để về mặc định"
      onPointerDown={(e) => {
        e.preventDefault()
        e.currentTarget.setPointerCapture(e.pointerId)
        start.current = { from: at(e), value }
        document.body.dataset.dragging = vertical ? 'row' : 'column'
      }}
      onPointerMove={(e) => start.current && onChange(clamp(start.current.value + (at(e) - start.current.from) * grow))}
      onLostPointerCapture={() => {
        start.current = null
        delete document.body.dataset.dragging
      }}
      onDoubleClick={() => onChange(fallback)}
      onKeyDown={(e) => {
        const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]
        if (!step) return
        e.preventDefault()
        onChange(clamp(value + step * grow * 24))
      }}
    />
  )
}
