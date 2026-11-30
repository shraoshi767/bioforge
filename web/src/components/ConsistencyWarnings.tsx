import type { ConsistencyWarning } from '../types'

/** Answers worth a second look (feature 5). These never change the advice. */
export default function ConsistencyWarnings({ warnings }: { warnings?: ConsistencyWarning[] }) {
  if (!warnings?.length) return null
  return (
    <section className="card consistency-panel" role="status" aria-labelledby="consistency-title">
      <h2 id="consistency-title">Please double-check these answers</h2>
      <ul>{warnings.map((w) => <li key={w.id}>{w.message}</li>)}</ul>
      <p className="help">
        These checks look for likely typing or unit mistakes. They do not change your results.
        If an answer was wrong, start a new check with the corrected value.
      </p>
    </section>
  )
}
