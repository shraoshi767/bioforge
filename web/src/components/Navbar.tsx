import type { ReactNode } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { ArrowUpRight } from './Icons'

export default function Navbar({ onHome, showHealthNav, account }: {
  onHome: boolean
  showHealthNav: boolean
  account?: ReactNode
}) {
  return (
    <header className={onHome ? 'topbar' : 'topbar topbar-solid'}>
      <Link to="/" className="logo liquid-glass" aria-label="Doc Or Not? home">d</Link>
      <nav aria-label="Main" className="navpill liquid-glass">
        <NavLink to="/" end>Home</NavLink>
        {showHealthNav && <NavLink to="/history">History</NavLink>}
        <Link to="/#what-you-get">What you get</Link>
        <NavLink to="/how-to-read">How to read this</NavLink>
        {showHealthNav && (
          <Link to="/check" className="navcta">New check <ArrowUpRight /></Link>
        )}
      </nav>
      <div className="topbar-end">{account}</div>
    </header>
  )
}
