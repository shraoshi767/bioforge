import type { Band } from '../types'

const RADIUS = 42
const LENGTH = 2 * Math.PI * RADIUS

// A model never justifies a certain 0 or 100 percent, so the ends are shown as limits.
function percentText(probability: number): string {
  const percent = probability * 100
  if (percent < 0.1) return '<0.1%'
  if (percent > 99.9) return '>99.9%'
  return `${percent.toFixed(1).replace(/\.0$/, '')}%`
}

// The ring fill shows the percentage; its colour follows the risk band, which is also
// written beside it, so colour is never the only signal.
export default function RiskCircle({ probability, band }: {
  probability: number | null
  band: Band | null
}) {
  const known = probability !== null && band !== null
  const text = known ? percentText(probability) : '–'
  return (
    <svg className="risk-circle" viewBox="0 0 100 100" role="img"
      aria-label={known ? `Estimated risk ${text}` : 'No estimate'}>
      <circle className="track" cx="50" cy="50" r={RADIUS} />
      {known && (
        <circle className={`value ring-${band}`} cx="50" cy="50" r={RADIUS}
          strokeDasharray={`${Math.max(probability, 0.01) * LENGTH} ${LENGTH}`}
          transform="rotate(-90 50 50)" />
      )}
      <text className="number" x="50" y={known ? 50 : 52}>{text}</text>
      {known && <text className="caption" x="50" y="68">estimated</text>}
    </svg>
  )
}
