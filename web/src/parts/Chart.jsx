import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { day, num } from '../format.js'

const M = { top: 14, right: 74, bottom: 26, left: 58 }
const ms = (iso) => Date.parse(iso)

function ticks(low, high, count) {
  const raw = (high - low) / count
  const base = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * base).find((s) => s >= raw)
  const out = []
  for (let v = Math.ceil(low / step) * step; v <= high; v += step) out.push(v)
  const digits = Math.max(0, -Math.floor(Math.log10(step) + 1e-9))
  return out.map((v) => [v, v.toLocaleString('vi-VN', { minimumFractionDigits: digits, maximumFractionDigits: digits })])
}

function months(from, to, room) {
  const total = (to - from) / 2629800000
  const step = [1, 2, 3, 6, 12, 24].find((s) => total / s <= room) ?? 24
  const out = []
  const d = new Date(from)
  d.setUTCDate(1)
  for (d.setUTCMonth(d.getUTCMonth() + 1); d <= to; d.setUTCMonth(d.getUTCMonth() + 1)) {
    if (d.getUTCMonth() % Math.min(step, 12) === 0 && (step < 24 || d.getUTCFullYear() % 2 === 0)) out.push(+d)
  }
  return out
}

/**
 * Biểu đồ đường theo ngày.
 * lines: [{ name, color, dates, values, tag }], band: { dates, low, high, name }, pending: chữ hiện ở vùng chưa tính xong.
 */
export default function Chart({ lines, band, height, unit, label, pending, extra }) {
  const box = useRef(null)
  const clip = useId()
  const [width, setWidth] = useState(0)
  const [hover, setHover] = useState(null)

  useEffect(() => {
    const watch = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    watch.observe(box.current)
    return () => watch.disconnect()
  }, [])

  const plot = useMemo(() => {
    if (!width) return null
    const dates = [...new Set(lines.flatMap((l) => l.dates))].sort()
    const values = [...lines.flatMap((l) => l.values), ...(band ? [...band.low, ...band.high] : [])]
    const spread = Math.max(...values) - Math.min(...values) || Math.abs(values[0]) * 0.02 || 1
    const low = Math.min(...values) - spread * 0.06
    const high = Math.max(...values) + spread * 0.06
    const from = ms(dates[0])
    const to = ms(dates.at(-1)) + (pending ? (ms(dates.at(-1)) - from) * 0.16 : 0)
    const x = (t) => M.left + ((t - from) / (to - from || 1)) * (width - M.left - M.right)
    const y = (v) => height - M.bottom - ((v - low) / (high - low)) * (height - M.top - M.bottom)
    const path = (ds, vs) => ds.map((d, i) => `${i ? 'L' : 'M'}${x(ms(d)).toFixed(1)} ${y(vs[i]).toFixed(1)}`).join('')
    // Nhãn cuối đường không được đè lên nhau.
    const tags = [
      ...lines.filter((l) => l.tag).map((l) => ({ text: l.tag, at: y(l.values.at(-1)), color: l.color, main: true })),
      ...(band ? [[band.high, 1], [band.low, 0]].map(([v]) => ({ text: num(v.at(-1), v.at(-1)), at: y(v.at(-1)) })) : []),
    ].sort((a, b) => a.at - b.at)
    tags.forEach((t, i) => { if (i && t.at - tags[i - 1].at < 16) t.at = tags[i - 1].at + 16 })
    return {
      dates, x, y, tags, from, to,
      today: band && x(ms(band.dates[0])),
      maps: lines.map((l) => new Map(l.dates.map((d, i) => [d, l.values[i]]))),
      bandMap: band && new Map(band.dates.map((d, i) => [d, [band.low[i], band.high[i]]])),
      paths: lines.map((l) => path(l.dates, l.values)),
      band: band && `${path(band.dates, band.high)}${path([...band.dates].reverse(), [...band.low].reverse()).replace('M', 'L')}Z`,
      yTicks: ticks(low, high, Math.max(3, Math.round(height / 74))),
      xTicks: months(from, to, (width - M.left - M.right) / 74),
    }
  }, [lines, band, height, width, pending])

  const pick = (e) => {
    const t = plot.from + ((e.clientX - box.current.getBoundingClientRect().left - M.left) / (width - M.left - M.right)) * (plot.to - plot.from)
    let a = 0
    let b = plot.dates.length - 1
    while (b - a > 1) {
      const c = (a + b) >> 1
      if (ms(plot.dates[c]) < t) a = c
      else b = c
    }
    setHover(t - ms(plot.dates[a]) < ms(plot.dates[b]) - t ? a : b)
  }
  const onKeyDown = (e) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key]
    if (!step) return
    e.preventDefault()
    setHover((h) => Math.min(plot.dates.length - 1, Math.max(0, (h ?? plot.dates.length - 1) + step)))
  }

  const at = plot && hover !== null && hover < plot.dates.length ? plot.dates[hover] : null
  const hx = at && plot.x(ms(at))

  return (
    <div className="chart" ref={box} style={{ height }} tabIndex={0} role="group" aria-label={label}
      onPointerMove={plot ? pick : undefined} onPointerLeave={() => setHover(null)} onKeyDown={plot ? onKeyDown : undefined} onBlur={() => setHover(null)}>
      {plot && (
        <svg width={width} height={height} aria-hidden="true">
          <defs>
            <pattern id={`${clip}h`} width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="7" height="7" fill="var(--wash)" opacity=".45" /><rect width="2" height="7" fill="#fff" />
            </pattern>
          </defs>
          {plot.today && (
            <>
              <rect x={plot.today} width={width - M.right - plot.today} y={M.top} height={height - M.top - M.bottom} className="future" />
              <text x={plot.today - 6} y={M.top + 11} textAnchor="end">Hôm nay</text>
            </>
          )}
          {plot.yTicks.map(([v, text]) => (
            <g key={v}>
              <line x1={M.left} x2={width - M.right} y1={plot.y(v)} y2={plot.y(v)} className="grid" />
              <text x={M.left - 10} y={plot.y(v)} dy=".34em" textAnchor="end">{text}</text>
            </g>
          ))}
          {plot.xTicks.map((t) => (
            <text key={t} x={plot.x(t)} y={height - 6} textAnchor="middle">
              {new Date(t).toISOString().slice(0, 7).split('-').reverse().join('/')}
            </text>
          ))}
          {pending && (
            <rect x={plot.x(ms(plot.dates.at(-1)))} width={plot.x(plot.to) - plot.x(ms(plot.dates.at(-1)))} y={M.top} height={height - M.top - M.bottom} fill={`url(#${clip}h)`} />
          )}
          {plot.band && <path d={plot.band} className="band grows" />}
          {plot.paths.map((d, i) => (
            <path key={lines[i].name} d={d} fill="none" stroke={lines[i].color} strokeWidth={lines[i].tag ? 2.5 : 1.75} strokeLinejoin="round" className={lines[i].tag ? 'grows' : undefined} />
          ))}
          {plot.tags.map((t) => (
            <text key={t.text + t.at} x={width - M.right + 8} y={t.at} dy=".34em" className={t.main ? 'end is-main' : 'end'} fill={t.main ? t.color : undefined}>{t.text}</text>
          ))}
          {at && (
            <g>
              <line x1={hx} x2={hx} y1={M.top} y2={height - M.bottom} className="cross" />
              {plot.maps.map((m, i) => m.has(at) && <circle key={lines[i].name} cx={hx} cy={plot.y(m.get(at))} r="4" fill={lines[i].color} stroke="#fff" strokeWidth="2" />)}
            </g>
          )}
        </svg>
      )}
      {at && (
        <div className="tip" style={hx > width / 2 ? { right: width - hx + 14 } : { left: hx + 14 }} aria-live="polite">
          <b>{day(at)}</b>
          {plot.maps.map((m, i) => m.has(at) && (
            <span key={lines[i].name}><i style={{ background: lines[i].color }} />{lines[i].name}<em>{num(m.get(at))} {unit}</em></span>
          ))}
          {plot.bandMap?.has(at) && <span><i className="is-band" />{band.name}<em>{plot.bandMap.get(at).map((v) => num(v)).join(' đến ')}</em></span>}
          {extra?.(at)}
        </div>
      )}
    </div>
  )
}
