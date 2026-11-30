import type { Band } from '../types'
import { motion, useReducedMotion } from 'framer-motion'

const RADIUS = 42

// A model never justifies a certain 0 or 100 percent, so the ends are shown as limits.
function percentText(probability: number): string {
  const percent = probability * 100
  if (percent < 0.1) return '<0.1%'
  if (percent > 99.9) return '>99.9%'
  return `${percent.toFixed(1).replace(/\.0$/, '')}%`
}

// The ring fill shows the percentage; its colour follows the risk band, which is also
// written beside it, so colour is never the only signal.
// With `bmi` the ring shows a measured BMI instead: the number is the BMI, the ring is full and
// its colour is the BMI category.
export default function RiskCircle({ probability, band, bmi = null, animate = false }: {
  probability: number | null
  band: Band | null
  bmi?: number | null
  animate?: boolean
}) {
  const prefersReducedMotion = useReducedMotion()
  const shouldAnimate = animate && !prefersReducedMotion
  const measured = bmi !== null && band !== null
  const known = (probability !== null || measured) && band !== null
  const fill = measured ? 1 : probability ?? 0
  const text = measured ? bmi.toFixed(1) : known ? percentText(probability!) : '–'
  return (
    <svg className={`risk-circle${shouldAnimate ? ' risk-circle-animated' : ''}`} viewBox="0 0 100 100" role="img"
      aria-label={measured ? `Measured BMI ${text}` : known ? `Estimated risk ${text}` : 'No estimate'}>
      <circle className="track" cx="50" cy="50" r={RADIUS} />
      {known && (
        shouldAnimate ? (
          <motion.circle
            className={`value ring-${band}`}
            cx="50"
            cy="50"
            r={RADIUS}
            pathLength={100}
            initial={{ strokeDasharray: '0 100' }}
            animate={{ strokeDasharray: `${Math.max(fill, 0.01) * 100} 100` }}
            transition={{ duration: 0.55, ease: 'easeOut' }}
            transform="rotate(-90 50 50)"
          />
        ) : (
          <circle className={`value ring-${band}`} cx="50" cy="50" r={RADIUS}
            pathLength={100}
            strokeDasharray={`${Math.max(fill, 0.01) * 100} 100`}
            transform="rotate(-90 50 50)" />
        )
      )}
      {shouldAnimate ? (
        <motion.text
          key={text}
          className="number"
          x="50"
          y={known ? 50 : 52}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.3 }}
        >
          {text}
        </motion.text>
      ) : (
        <text className="number" x="50" y={known ? 50 : 52}>{text}</text>
      )}
      {known && <text className="caption" x="50" y="68">{measured ? 'BMI' : 'estimated'}</text>}
    </svg>
  )
}
