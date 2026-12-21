import React, { useState } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import {
  Bell,
  BellOff,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Radio,
  ShieldCheck,
  Sparkles,
  Target,
  Trophy,
  User,
  X,
  ListOrdered,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useMatch } from '../context/MatchContext'

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/match/demo', label: 'Live Centre', icon: Radio, live: true },
  { to: '/commentary', label: 'Commentary', icon: ListOrdered },
  { to: '/predictions', label: 'Predictions', icon: Target },
  { to: '/leaderboard', label: 'Leaderboard', icon: Trophy },
  { to: '/chat', label: 'Fan Chat', icon: MessageSquare },
  { to: '/ask', label: 'Ask AI', icon: Sparkles },
]

export default function Layout({ children }) {
  const { user, isAuthenticated, isAdmin, logout } = useAuth()
  const { scoreboard, wsStatus, wicketAlerts, toggleWicketAlerts } = useMatch()
  const [mobileOpen, setMobileOpen] = useState(false)
  const navigate = useNavigate()

  const handleLogout = () => {
    logout()
    setMobileOpen(false)
    navigate('/')
  }

  const wsBadge =
    wsStatus === 'connected'
      ? { label: 'LIVE WS', cls: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300' }
      : wsStatus === 'reconnecting'
        ? { label: 'RECONNECTING', cls: 'border-amber-500/40 bg-amber-500/15 text-amber-300' }
        : { label: 'CONNECTING', cls: 'border-navy-600 bg-navy-800 text-slate-300' }

  return (
    <div className="min-h-screen flex flex-col">
      {/* Top Navbar */}
      <header className="sticky top-0 z-40 border-b border-navy-700/70 bg-navy-950/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
          {/* Brand */}
          <Link to="/" className="flex items-center gap-2.5 shrink-0" aria-label="Krikbuzz Live Home">
            <img src="/icon.svg" alt="" className="h-9 w-9 rounded-xl" />
            <div className="leading-tight">
              <span className="font-display text-lg font-bold tracking-tight text-white">
                Krik<span className="text-pitch-400">buzz</span>
              </span>
              <span className="ml-1.5 rounded bg-pitch-500/20 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-pitch-400">
                Live
              </span>
            </div>
          </Link>

          {/* Desktop Navigation */}
          <nav aria-label="Primary navigation" className="hidden lg:flex items-center gap-1">
            {NAV_ITEMS.map(({ to, label, icon: Icon, live }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-pitch-500/15 text-pitch-400 border border-pitch-500/30'
                      : 'text-slate-300 hover:bg-navy-800/80 hover:text-white border border-transparent'
                  }`
                }
              >
                <Icon className="h-4 w-4" />
                <span>{label}</span>
                {live && <span className="live-dot ml-0.5" />}
              </NavLink>
            ))}
            {isAdmin && (
              <NavLink
                to="/admin"
                className={({ isActive }) =>
                  `inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                      : 'text-amber-300/90 hover:bg-navy-800/80 border border-transparent'
                  }`
                }
              >
                <ShieldCheck className="h-4 w-4" />
                Admin
              </NavLink>
            )}
          </nav>

          {/* Right Controls */}
          <div className="flex items-center gap-2">
            {/* Compact Live Score Ticker */}
            {scoreboard && (
              <Link
                to="/match/demo"
                className="hidden xl:inline-flex items-center gap-2 rounded-full border border-navy-700 bg-navy-900/90 px-3 py-1 text-xs font-semibold text-white tabular-nums hover:border-pitch-500/40"
              >
                <span className="live-dot" />
                <span className="text-slate-400">
                  {scoreboard.batting_team === scoreboard.team_a
                    ? scoreboard.team_a_short
                    : scoreboard.team_b_short}
                </span>
                <span>
                  {scoreboard.runs}/{scoreboard.wickets} ({scoreboard.overs})
                </span>
              </Link>
            )}

            <span
              className={`hidden sm:inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-bold tracking-wider ${wsBadge.cls}`}
              title="WebSocket connection state"
            >
              {wsBadge.label}
            </span>

            <button
              type="button"
              onClick={toggleWicketAlerts}
              className="hidden sm:inline-flex h-9 w-9 items-center justify-center rounded-xl border border-navy-700 bg-navy-900 text-slate-300 transition hover:border-pitch-500/40 hover:text-white"
              title={wicketAlerts ? 'Disable wicket push alerts' : 'Enable wicket push alerts'}
              aria-label={wicketAlerts ? 'Disable wicket alerts' : 'Enable wicket alerts'}
            >
              {wicketAlerts ? <Bell className="h-4 w-4 text-pitch-400" /> : <BellOff className="h-4 w-4" />}
            </button>

            {isAuthenticated ? (
              <div className="hidden md:flex items-center gap-2">
                <Link
                  to="/profile"
                  className="inline-flex items-center gap-2 rounded-xl border border-navy-700 bg-navy-900 px-3 py-1.5 text-sm font-medium text-white hover:border-pitch-500/40"
                >
                  <User className="h-4 w-4 text-pitch-400" />
                  <span className="max-w-[110px] truncate">{user?.name}</span>
                </Link>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-navy-700 bg-navy-900 text-slate-300 hover:border-rose-500/50 hover:text-rose-300"
                  title="Log out"
                  aria-label="Log out"
                >
                  <LogOut className="h-4 w-4" />
                </button>
              </div>
            ) : (
              <div className="hidden md:flex items-center gap-2">
                <Link to="/login" className="btn-secondary py-2 px-3.5 text-xs">
                  Log in
                </Link>
                <Link to="/signup" className="btn-primary py-2 px-3.5 text-xs">
                  Sign up
                </Link>
              </div>
            )}

            {/* Mobile Hamburger */}
            <button
              type="button"
              className="inline-flex lg:hidden h-10 w-10 items-center justify-center rounded-xl border border-navy-700 bg-navy-900 text-slate-200"
              onClick={() => setMobileOpen((v) => !v)}
              aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
              aria-expanded={mobileOpen}
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="border-t border-navy-800 bg-navy-950/95 px-4 py-4 lg:hidden">
            <nav aria-label="Mobile navigation" className="grid gap-1">
              {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={() => setMobileOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium ${
                      isActive ? 'bg-pitch-500/15 text-pitch-400' : 'text-slate-200 hover:bg-navy-800'
                    }`
                  }
                >
                  <Icon className="h-4 w-4" />
                  {label}
                </NavLink>
              ))}
              {isAdmin && (
                <NavLink
                  to="/admin"
                  onClick={() => setMobileOpen(false)}
                  className="flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium text-amber-300 hover:bg-navy-800"
                >
                  <ShieldCheck className="h-4 w-4" />
                  Admin Dashboard
                </NavLink>
              )}
              <div className="mt-3 border-t border-navy-800 pt-3 flex flex-col gap-2">
                {isAuthenticated ? (
                  <>
                    <Link
                      to="/profile"
                      onClick={() => setMobileOpen(false)}
                      className="btn-secondary justify-start"
                    >
                      <User className="h-4 w-4" />
                      {user?.name} ({user?.role})
                    </Link>
                    <button type="button" onClick={handleLogout} className="btn-secondary text-rose-300">
                      <LogOut className="h-4 w-4" />
                      Log out
                    </button>
                  </>
                ) : (
                  <div className="grid grid-cols-2 gap-2">
                    <Link to="/login" onClick={() => setMobileOpen(false)} className="btn-secondary">
                      Log in
                    </Link>
                    <Link to="/signup" onClick={() => setMobileOpen(false)} className="btn-primary">
                      Sign up
                    </Link>
                  </div>
                )}
              </div>
            </nav>
          </div>
        )}
      </header>

      {/* Main content */}
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
        {children}
      </main>

      {/* Footer */}
      <footer className="border-t border-navy-800/80 bg-navy-950/60 py-6 text-center text-xs text-slate-400">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 sm:px-6">
          <p className="font-medium text-slate-300">
            Krikbuzz Live — India AI Open Round 2
          </p>
          <p>Real-time FastAPI WebSockets • MongoDB • Google Gemini AI</p>
        </div>
      </footer>
    </div>
  )
}
