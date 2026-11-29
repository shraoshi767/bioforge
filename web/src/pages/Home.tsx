import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import BlurText from '../components/BlurText'
import FadingVideo from '../components/FadingVideo'
import {
  ArrowUpRight, Clock, Globe, ImageIcon, LightbulbIcon, MovieIcon, Play,
} from '../components/Icons'
import Rise from '../components/Rise'
import { HERO_VIDEO, SECOND_VIDEO } from '../media'
import type { FormConfig } from '../types'

const AREAS = ['Blood pressure', 'Diabetes', 'Stroke', 'Weight', 'Kidneys']

const CARDS = [
  {
    title: 'Risk Profile',
    Icon: ImageIcon,
    tags: ['Five Conditions', 'Percentage Score', 'Low to High', 'Clear Reasons'],
    body: 'See how closely your answers resemble people in health datasets who live with each condition.',
  },
  {
    title: 'Visit Advice',
    Icon: MovieIcon,
    tags: ['Written Rules', 'Most Urgent Wins', 'Suggested Checks', 'Not a Diagnosis'],
    body: 'Written rules turn your results and measured values into advice on when to see a doctor.',
  },
  {
    title: 'Plain Report',
    Icon: LightbulbIcon,
    tags: ['Everyday Words', 'Auto Checked', 'Saved History', 'Delete Anytime'],
    body: 'A report explains your results in everyday language. Save it to look back on, or delete it.',
  },
]

export default function Home({ form }: { form: FormConfig }) {
  const { hash, key } = useLocation()
  const steps = form.sections.length
  const questions = form.sections.reduce((n, s) => n + s.fields.length, 0)

  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: 'smooth' })
  }, [hash, key])

  return (
    <>
      <section className="hero" aria-labelledby="hero-title">
        <FadingVideo src={HERO_VIDEO} className="hero-video" />
        <div className="hero-layer">
          <div className="hero-content">
            <Rise delay={0.4}>
              <div className="badge-pill liquid-glass">
                <span className="badge-new">New</span>
                <span>A check-in for five common conditions</span>
              </div>
            </Rise>
            <BlurText id="hero-title" className="headline" text="Know When It Is Time to See a Doctor" />
            <Rise delay={0.8}>
              <p className="subheading">
                Answer a few questions about your health and habits. Doc Or Not? estimates your
                risk profile and suggests a sensible next step. It is not a diagnosis.
              </p>
            </Rise>
            <Rise delay={1.1} className="hero-actions">
              <Link to="/check" className="cta-glass liquid-glass-strong">
                Start Your Check <ArrowUpRight />
              </Link>
              <Link to="/how-to-read" className="cta-text">How to Read It <Play /></Link>
            </Rise>
            <Rise delay={1.3} className="stats">
              <div className="stat liquid-glass">
                <Clock />
                <p className="stat-number">{steps} Steps</p>
                <p className="stat-label">{questions} questions, at your own pace</p>
              </div>
              <div className="stat liquid-glass">
                <Globe />
                <p className="stat-number">{AREAS.length}</p>
                <p className="stat-label">Common conditions in one check</p>
              </div>
            </Rise>
          </div>
          <Rise delay={1.4} className="areas">
            <p className="areas-chip liquid-glass">One check-in covering</p>
            <ul>{AREAS.map((area) => <li key={area}>{area}</li>)}</ul>
          </Rise>
        </div>
      </section>

      <section id="what-you-get" className="capabilities" aria-labelledby="capabilities-title">
        <FadingVideo src={SECOND_VIDEO} className="cover-video" />
        <div className="capabilities-content">
          <Rise whenSeen className="capabilities-header">
            <p className="kicker">// What you get</p>
            <h2 id="capabilities-title">Health<br />explained</h2>
          </Rise>
          <div className="capability-grid">
            {CARDS.map(({ title, Icon, tags, body }, i) => (
              <Rise key={title} whenSeen delay={i * 0.15} className="capability-slot">
                <article className="capability liquid-glass">
                  <div className="capability-top">
                    <span className="capability-icon liquid-glass"><Icon /></span>
                    <ul className="capability-tags">
                      {tags.map((tag) => <li className="liquid-glass" key={tag}>{tag}</li>)}
                    </ul>
                  </div>
                  <div className="capability-gap" />
                  <h3>{title}</h3>
                  <p>{body}</p>
                </article>
              </Rise>
            ))}
          </div>
        </div>
      </section>
    </>
  )
}
