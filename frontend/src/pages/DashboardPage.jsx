import React from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  ListOrdered,
  MessageSquare,
  Radio,
  Sparkles,
  Target,
  Trophy,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useMatch } from '../context/MatchContext'
import Scoreboard from '../components/Scoreboard'
import BallChip from '../components/BallChip'
import { ErrorBanner, LoadingState } from '../components/StateViews'

export default function DashboardPage() {
  const { user, isAuthenticated } = useAuth()
  const { scoreboard, balls, leaderboard, currentUserRank, wsStatus, loading, error, refreshScoreboard } = useMatch()

  if (loading && !scoreboard) {
    return <LoadingState message="Loading live dashboard..." rows={4} />
  }

  const latestBalls = [...balls].reverse().slice(0, 5)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white sm:text-3xl">
            {isAuthenticated ? `Welcome, ${user.name}` : 'Krikbuzz Live Dashboard'}
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Real-time match telemetry, predictions, leaderboard standings, and AI match intelligence.
          </p>
        </div>
        <Link to="/match/demo" className="btn-primary">
          <Radio className="h-4 w-4" />
          Open Live Centre
          <ArrowRight className="h-4 w-4" />
        </Link>
      </div>

      <ErrorBanner message={error} onRetry={refreshScoreboard} />

      {/* Top stats strip */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Match Score</p>
          <p className="mt-1 font-display text-2xl font-bold text-white tabular-nums">
            {scoreboard ? `${scoreboard.runs}/${scoreboard.wickets}` : '—'}
          </p>
          <p className="text-xs text-pitch-400 tabular-nums">
            {scoreboard ? `${scoreboard.overs} ov • CRR ${scoreboard.run_rate}` : 'Connecting...'}
          </p>
        </div>
        <div className="card p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Boundaries</p>
          <p className="mt-1 font-display text-2xl font-bold text-white tabular-nums">
            {scoreboard ? `${scoreboard.fours} × 4  •  ${scoreboard.sixes} × 6` : '—'}
          </p>
          <p className="text-xs text-slate-400">Across current match cycle</p>
        </div>
        <div className="card p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Your Rank</p>
          <p className="mt-1 font-display text-2xl font-bold text-white tabular-nums">
            {currentUserRank ? `#${currentUserRank.rank}` : isAuthenticated ? 'Unranked' : 'Guest'}
          </p>
          <p className="text-xs text-slate-400">
            {currentUserRank
              ? `${currentUserRank.total_points} pts (${currentUserRank.correct_predictions} exact)`
              : 'Submit a prediction to rank'}
          </p>
        </div>
        <div className="card p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Deliveries Streamed</p>
          <p className="mt-1 font-display text-2xl font-bold text-white tabular-nums">
            {scoreboard ? scoreboard.total_balls_stored : balls.length}
          </p>
          <p className="text-xs text-emerald-400 capitalize">WebSocket: {wsStatus}</p>
        </div>
      </div>

      {/* Main scoreboard */}
      {scoreboard && <Scoreboard scoreboard={scoreboard} wsStatus={wsStatus} />}

      {/* Bottom grid */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Recent balls */}
        <div className="card p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-display text-lg font-bold text-white flex items-center gap-2">
              <ListOrdered className="h-5 w-5 text-pitch-400" />
              Latest Deliveries
            </h2>
            <Link to="/commentary" className="text-xs font-semibold text-pitch-400 hover:underline">
              Full commentary →
            </Link>
          </div>
          {latestBalls.length === 0 ? (
            <p className="text-sm text-slate-400">Waiting for first ball...</p>
          ) : (
            <div className="space-y-2.5">
              {latestBalls.map((b) => (
                <div
                  key={b.seq}
                  className="flex items-start gap-3 rounded-xl border border-navy-800 bg-navy-950/60 p-3"
                >
                  <BallChip ball={b} size="sm" />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                      <span className="font-semibold text-slate-200">
                        Ov {b.over}.{b.ball} • {b.bowler} to {b.batsman}
                      </span>
                      <span className="tabular-nums">#{b.seq}</span>
                    </div>
                    <p className="mt-1 text-sm text-slate-300">
                      {b.commentary || 'Generating AI commentary...'}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Quick Actions + Mini Leaderboard */}
        <div className="space-y-4">
          <div className="card p-5 space-y-2.5">
            <h2 className="font-display text-base font-bold text-white mb-2">Quick Actions</h2>
            <Link to="/predictions" className="btn-primary w-full justify-between">
              <span className="flex items-center gap-2"><Target className="h-4 w-4" /> Predict Next Over</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link to="/ask" className="btn-secondary w-full justify-between">
              <span className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-pitch-400" /> Ask the Match AI</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link to="/chat" className="btn-secondary w-full justify-between">
              <span className="flex items-center gap-2"><MessageSquare className="h-4 w-4 text-sky-400" /> Join Fan Chat</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          <div className="card p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-display text-base font-bold text-white flex items-center gap-2">
                <Trophy className="h-4 w-4 text-amber-400" /> Top Predictors
              </h2>
              <Link to="/leaderboard" className="text-xs font-semibold text-pitch-400 hover:underline">
                View all
              </Link>
            </div>
            {leaderboard.length === 0 ? (
              <p className="text-xs text-slate-400">No scored predictions yet. Be the first!</p>
            ) : (
              <div className="space-y-2">
                {leaderboard.slice(0, 5).map((row) => (
                  <div
                    key={row.user_id}
                    className="flex items-center justify-between rounded-xl bg-navy-950/60 px-3 py-2 text-sm"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <span className="font-bold text-amber-400 tabular-nums w-6">#{row.rank}</span>
                      <span className="truncate font-medium text-white">{row.username}</span>
                    </div>
                    <span className="font-bold text-pitch-400 tabular-nums">{row.total_points} pts</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
