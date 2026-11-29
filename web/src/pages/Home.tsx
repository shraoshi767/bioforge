import { Link } from 'react-router-dom'
import FloralAccent from '../components/FloralAccent'

const HEALTH_AREAS = ['Blood pressure', 'Diabetes', 'Stroke', 'Weight health', 'Kidney health']

export default function Home() {
  return (
    <div className="landing-page">
      <section className="landing-hero" aria-labelledby="landing-title">
        <div className="landing-copy">
          <p className="landing-eyebrow"><span aria-hidden="true">✦</span> A calmer place to begin</p>
          <h1 id="landing-title">Doc Or <em>Not?</em></h1>
          <p className="landing-tagline">know when to see a doctor</p>
          <p className="landing-description">
            A thoughtful health check-in to help you understand your risk profile and choose a
            sensible next step — at your own pace.
          </p>
          <div className="landing-actions">
            <Link className="button" to="/check">
              Start a new check <span aria-hidden="true">↗</span>
            </Link>
            <Link className="button button-quiet" to="/history">View history</Link>
          </div>
          <p className="landing-reassurance">
            <span aria-hidden="true">✿</span>
            Estimates are a starting point for a conversation with a doctor, never a diagnosis.
          </p>
        </div>

        <div className="hero-visual" aria-hidden="true">
          <div className="hero-orb"><span className="hero-orb-glint" /></div>
          <div className="hero-orb-small" />
          <div className="hero-orb-speck" />
          <FloralAccent className="floral-accent floral-accent--hero" />
          <span className="hero-caption">A little clarity, with care</span>
        </div>

        <div className="landing-areas" aria-label="Health areas covered">
          <span className="landing-areas-label">A gentle check-in across</span>
          {HEALTH_AREAS.map((area) => <span className="landing-area" key={area}>{area}</span>)}
        </div>
      </section>
    </div>
  )
}
