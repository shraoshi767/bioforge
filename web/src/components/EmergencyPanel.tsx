import type { Ref } from 'react'
import type { Emergency } from '../types'

export default function EmergencyPanel({ emergency, headingRef }: {
  emergency: Emergency
  headingRef?: Ref<HTMLHeadingElement>
}) {
  return (
    <section className="level level-emergency" role="alert">
      <h1 ref={headingRef} tabIndex={-1}>Seek emergency care now</h1>
      <p>{emergency.message}</p>
      <div className="row">
        {emergency.numbers.map((n) => (
          <a className="call" key={n.number} href={`tel:${n.number}`}>
            Call {n.number}<span>{n.label}</span>
          </a>
        ))}
      </div>
      {!emergency.verified && (
        <p className="note">If a number does not connect, go to the nearest hospital.</p>
      )}
    </section>
  )
}
