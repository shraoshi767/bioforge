type BloomProps = {
  x: number
  y: number
  scale: number
  tone?: 'gold' | 'rose'
}

function Bloom({ x, y, scale, tone = 'gold' }: BloomProps) {
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`}>
      {[0, 60, 120, 180, 240, 300].map((angle) => (
        <ellipse key={angle} className={`floral-petal floral-petal--${tone}`}
          cx="0" cy="-13" rx="6.5" ry="13" transform={`rotate(${angle})`} />
      ))}
      <circle className="floral-center" r="5.5" />
    </g>
  )
}

export default function FloralAccent({ className }: { className: string }) {
  return (
    <svg className={className} viewBox="0 0 280 340" aria-hidden="true" focusable="false">
      <path className="floral-stem" d="M121 326C131 274 137 228 154 182c15-42 32-76 42-119" />
      <path className="floral-stem" d="M139 245c-26-26-48-54-67-94" />
      <path className="floral-stem" d="M131 276c27-24 52-41 83-55" />
      <path className="floral-leaf" d="M112 286c-31-5-45-22-49-46 28 1 45 14 49 46Z" />
      <path className="floral-leaf" d="M150 226c27-25 49-27 70-15-17 23-39 29-70 15Z" />
      <path className="floral-leaf" d="M94 181c-27-13-38-33-34-55 25 9 37 26 34 55Z" />
      <Bloom x={197} y={57} scale={1.2} />
      <Bloom x={72} y={126} scale={0.82} tone="rose" />
      <Bloom x={222} y={211} scale={0.72} />
    </svg>
  )
}
