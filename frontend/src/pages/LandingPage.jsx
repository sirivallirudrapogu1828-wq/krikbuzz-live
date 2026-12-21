import React from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  MessageSquare,
  Radio,
  Shield,
  Sparkles,
  Target,
  Trophy,
  Zap,
} from 'lucide-react'
import Scoreboard from '../components/Scoreboard'
import { useMatch } from '../context/MatchContext'
import { useAuth } from '../context/AuthContext'

const FEATURES = [
  {
    icon: Radio,
    title: 'Sub-Second Live WebSockets',
    desc: 'Every delivery broadcasts instantaneously via native FastAPI WebSockets with gap-free reconnect replay.',
  },
  {
    icon: Sparkles,
    title: 'Grounded AI Commentary & Q&A',
    desc: 'Google Gemini generates crisp one-line ball commentary asynchronously and answers questions strictly from MongoDB.',
  },
  {
    icon: Target,
    title: 'Next-Over Predictions',
    desc: 'Call 0-5, 6-10, or 11+ runs before the over starts. Earn 10 pts exact, 3 pts adjacent, live on the leaderboard.',
  },
  {
    icon: MessageSquare,
    title: 'AI-Moderated Fan Chat',
    desc: 'Live stadium energy protected by sliding-window rate limits (5 msgs / 10s) and Gemini content moderation.',
  },
  {
    icon: Trophy,
    title: 'Live Ranked Leaderboard',
    desc: 'Track ranks, points, and exact prediction accuracy updated automatically when every over completes.',
  },
  {
    icon: Shield,
    title: 'Role-Enforced Security',
    desc: 'Argon2 password hashing, JWT authentication, and server-side fan/admin RBAC protecting simulator controls.',
  },
]

export default function LandingPage() {
  const { scoreboard, wsStatus, loading } = useMatch()
  const { isAuthenticated } = useAuth()

  return (
    <div className="space-y-12 pb-6">
      {/* Hero Section */}
      <section className="grid gap-10 lg:grid-cols-[1.15fr_1fr] lg:items-center pt-2 sm:pt-6">
        <div className="space-y-6 animate-fade-up">
          <div className="inline-flex items-center gap-2 rounded-full border border-pitch-500/35 bg-pitch-500/10 px-3.5 py-1.5 text-xs font-semibold text-pitch-400">
            <span className="live-dot" />
            <span>India AI Open Round 2 • Always-On Live Showcase</span>
          </div>

          <h1 className="font-display text-4xl font-bold tracking-tight text-white sm:text-5xl lg:text-6xl leading-[1.08]">
            Cricket Scores, <span className="text-pitch-400">Reimagined</span> in Real Time with AI.
          </h1>

          <p className="max-w-xl text-base text-slate-300 sm:text-lg leading-relaxed">
            Follow every ball under a second, predict the next over for leaderboard glory, chat with
            fans safely, and ask Gemini anything about the live match — grounded 100% in MongoDB.
          </p>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <Link to="/match/demo" className="btn-primary px-6 py-3 text-sm">
              <Zap className="h-4 w-4" />
              Watch Live Match
              <ArrowRight className="h-4 w-4" />
            </Link>
            {isAuthenticated ? (
              <Link to="/dashboard" className="btn-secondary px-6 py-3 text-sm">
                Open Dashboard
              </Link>
            ) : (
              <Link to="/signup" className="btn-secondary px-6 py-3 text-sm">
                Join Free as Fan
              </Link>
            )}
            <Link to="/ask" className="btn-secondary px-5 py-3 text-sm border-pitch-500/30 text-pitch-400">
              <Sparkles className="h-4 w-4" />
              Ask the Match
            </Link>
          </div>

          <div className="flex flex-wrap items-center gap-6 pt-2 text-xs text-slate-400">
            <span className="flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-pitch-400" />
              Ball every ~2.5s
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-sky-400" />
              Missed-ball replay
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-violet-400" />
              Zero hallucinated stats
            </span>
          </div>
        </div>

        {/* Live scoreboard preview */}
        <div className="animate-fade-up">
          {loading || !scoreboard ? (
            <div className="card h-64 animate-pulse p-6 flex flex-col justify-center items-center text-slate-400 gap-2">
              <Radio className="h-6 w-6 animate-pulse text-pitch-400" />
              <span className="text-sm">Connecting to live demo match...</span>
            </div>
          ) : (
            <div className="space-y-3">
              <Scoreboard scoreboard={scoreboard} wsStatus={wsStatus} compact />
              <div className="grid grid-cols-3 gap-3 text-center">
                <Link to="/predictions" className="card card-hover py-3 px-2 text-xs font-semibold text-slate-200">
                  Predict Over
                </Link>
                <Link to="/commentary" className="card card-hover py-3 px-2 text-xs font-semibold text-slate-200">
                  Live Commentary
                </Link>
                <Link to="/chat" className="card card-hover py-3 px-2 text-xs font-semibold text-slate-200">
                  Fan Chat
                </Link>
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Feature grid */}
      <section aria-labelledby="features-heading" className="space-y-6">
        <div className="text-center max-w-2xl mx-auto">
          <h2 id="features-heading" className="font-display text-2xl font-bold text-white sm:text-3xl">
            Engineered End-to-End for Production Scale
          </h2>
          <p className="mt-2 text-sm text-slate-400">
            Real database persistence, real WebSockets, real AI guardrails — zero mock data shortcuts.
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, desc }) => (
            <article key={title} className="card card-hover p-5">
              <div className="mb-3 inline-flex h-10 w-10 items-center justify-center rounded-xl bg-pitch-500/15 text-pitch-400 border border-pitch-500/25">
                <Icon className="h-5 w-5" />
              </div>
              <h3 className="font-display text-base font-bold text-white">{title}</h3>
              <p className="mt-1.5 text-sm text-slate-400 leading-relaxed">{desc}</p>
            </article>
          ))}
        </div>
      </section>
    </div>
  )
}
