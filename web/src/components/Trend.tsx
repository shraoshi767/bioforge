import { useState } from 'react'
import type { Band, Summary } from '../types'

// One small chart per condition (a single series each), oldest to newest.
const LEVELS: Band[] = ['low', 'medium', 'high']
const NAMES = { low: 'Low', medium: 'Medium', high: 'High' }
const W = 320
const H = 120
const LEFT = 58
const RIGHT = 10
const TOP = 12
const BOTTOM = 20

const day = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: '2-digit' })

function Chart({ name, points }: { name: string; points: { date: string; band: Band | null }[] }) {
  const [active, setActive] = useState<number | null>(null)
  const x = (i: number) =>
    LEFT + (points.length === 1 ? 0 : (i * (W - LEFT - RIGHT)) / (points.length - 1))
  const y = (band: Band) => H - BOTTOM - (LEVELS.indexOf(band) * (H - TOP - BOTTOM)) / 2
  // Gaps (no estimate that day) break the line.
  const path = points
    .map((p, i) =>
      p.band ? `${i && points[i - 1].band ? 'L' : 'M'}${x(i)},${y(p.band)}` : '')
    .join(' ')
  const shown = active === null ? null : points[active]
  return (
    <figure className="trend">
      <figcaption>{name}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img"
        aria-label={`${name} risk band over time: ${points
          .map((p) => `${day(p.date)} ${p.band ? NAMES[p.band] : 'no estimate'}`)
          .join(', ')}`}
        onMouseLeave={() => setActive(null)}>
        {LEVELS.map((level) => (
          <g key={level}>
            <line className="gridline" x1={LEFT - 6} x2={W - RIGHT} y1={y(level)} y2={y(level)} />
            <text x={0} y={y(level) + 4}>{NAMES[level]}</text>
          </g>
        ))}
        <text x={LEFT - 6} y={H - 4}>{day(points[0].date)}</text>
        <text x={W - RIGHT} y={H - 4} textAnchor="end">{day(points[points.length - 1].date)}</text>
        <path className="series" d={path} />
        {points.map((p, i) => (
          <g key={i}>
            {p.band && <circle className="marker" cx={x(i)} cy={y(p.band)} r={4.5} />}
            <rect className="hit" x={x(i) - 12} y={0} width={24} height={H}
              onMouseEnter={() => setActive(i)} onClick={() => setActive(i)} />
          </g>
        ))}
      </svg>
      <p className="help" aria-live="polite">
        {shown
          ? `${day(shown.date)}: ${shown.band ? NAMES[shown.band] : 'no estimate'}`
          : 'Point at the chart to read a value.'}
      </p>
    </figure>
  )
}

export default function Trend({ records }: { records: Summary[] }) {
  const ordered = [...records].filter((r) => !r.urgent).reverse()
  if (ordered.length < 2) return null
  const diseases = ordered[ordered.length - 1].results
  const charts = diseases
    .map((d) => ({
      name: d.name,
      points: ordered.map((r) => ({
        date: r.created_at,
        band: r.results.find((x) => x.disease === d.disease)?.band ?? null,
      })),
    }))
    .filter((c) => c.points.filter((p) => p.band).length >= 2)
  if (!charts.length) return null
  return (
    <section>
      <h2>How your bands have changed</h2>
      <p className="help">
        Records made with different model versions are not exactly comparable. The list below
        shows the same values as text.
      </p>
      <div className="grid">{charts.map((c) => <Chart key={c.name} {...c} />)}</div>
    </section>
  )
}
