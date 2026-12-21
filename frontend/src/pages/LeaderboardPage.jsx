import React, { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { Medal, RefreshCw, Target, Trophy } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useMatch } from '../context/MatchContext'
import { EmptyState } from '../components/StateViews'

export default function LeaderboardPage() {
  const { user } = useAuth()
  const { leaderboard, currentUserRank, refreshLeaderboard } = useMatch()

  useEffect(() => {
    refreshLeaderboard()
  }, [refreshLeaderboard])

  const top3 = leaderboard.slice(0, 3)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white sm:text-3xl flex items-center gap-2.5">
            <Trophy className="h-6 w-6 text-amber-400" />
            Live Leaderboard
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Updated automatically via WebSocket every time an over finishes. Ties share rank consistently.
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={refreshLeaderboard} className="btn-secondary">
            <RefreshCw className="h-4 w-4" /> Refresh
          </button>
          <Link to="/predictions" className="btn-primary">
            <Target className="h-4 w-4" /> Predict Next Over
          </Link>
        </div>
      </div>

      {/* Current user highlight */}
      {currentUserRank && (
        <div className="card border-pitch-500/40 bg-pitch-500/10 px-5 py-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-pitch-500 font-display text-lg font-bold text-navy-950 tabular-nums">
              #{currentUserRank.rank}
            </span>
            <div>
              <p className="text-xs font-bold uppercase tracking-wider text-pitch-400">Your Current Rank</p>
              <p className="font-semibold text-white">{currentUserRank.username}</p>
            </div>
          </div>
          <div className="flex items-center gap-6 text-sm tabular-nums">
            <div>
              <p className="text-xs text-slate-400">Points</p>
              <p className="font-bold text-white">{currentUserRank.total_points}</p>
            </div>
            <div>
              <p className="text-xs text-slate-400">Exact</p>
              <p className="font-bold text-emerald-300">{currentUserRank.correct_predictions}</p>
            </div>
            <div>
              <p className="text-xs text-slate-400">Total</p>
              <p className="font-bold text-slate-200">{currentUserRank.total_predictions}</p>
            </div>
          </div>
        </div>
      )}

      {leaderboard.length === 0 ? (
        <EmptyState
          title="No rankings yet"
          description="Submit predictions before upcoming overs start — points post as soon as each over finishes!"
          action={
            <Link to="/predictions" className="btn-primary">
              Make First Prediction
            </Link>
          }
        />
      ) : (
        <>
          {/* Top 3 Podium Cards */}
          {top3.length > 0 && (
            <div className="grid gap-4 sm:grid-cols-3">
              {top3.map((row, idx) => {
                const medalColor =
                  idx === 0
                    ? 'text-amber-300 border-amber-400/40 bg-amber-500/10'
                    : idx === 1
                      ? 'text-slate-200 border-slate-400/30 bg-slate-500/10'
                      : 'text-orange-300 border-orange-400/30 bg-orange-500/10'
                return (
                  <div key={row.user_id} className={`card p-5 border ${medalColor}`}>
                    <div className="flex items-center justify-between">
                      <span className="font-display text-2xl font-bold tabular-nums">#{row.rank}</span>
                      <Medal className="h-6 w-6" />
                    </div>
                    <p className="mt-3 font-display text-lg font-bold text-white truncate">{row.username}</p>
                    <p className="mt-1 text-2xl font-bold text-pitch-400 tabular-nums">
                      {row.total_points} <span className="text-xs font-medium text-slate-400">pts</span>
                    </p>
                    <p className="mt-1 text-xs text-slate-400 tabular-nums">
                      {row.correct_predictions} exact / {row.total_predictions} total
                    </p>
                  </div>
                )
              })}
            </div>
          )}

          {/* Full Table */}
          <div className="card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-navy-950/70 text-xs uppercase tracking-wider text-slate-400 border-b border-navy-700">
                  <tr>
                    <th className="py-3.5 px-4 font-semibold">Rank</th>
                    <th className="py-3.5 px-4 font-semibold">Fan</th>
                    <th className="py-3.5 px-4 text-right font-semibold">Points</th>
                    <th className="py-3.5 px-4 text-right font-semibold">Correct</th>
                    <th className="py-3.5 px-4 text-right font-semibold">Predictions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800/80 tabular-nums">
                  {leaderboard.map((row) => {
                    const isMe = user?.id === row.user_id
                    return (
                      <tr
                        key={row.user_id}
                        className={isMe ? 'bg-pitch-500/10' : 'hover:bg-navy-800/40'}
                      >
                        <td className="py-3.5 px-4 font-bold text-amber-400">#{row.rank}</td>
                        <td className="py-3.5 px-4 font-semibold text-white">
                          {row.username}
                          {isMe && (
                            <span className="ml-2 rounded bg-pitch-500/20 px-1.5 py-0.5 text-[10px] font-bold uppercase text-pitch-400">
                              You
                            </span>
                          )}
                        </td>
                        <td className="py-3.5 px-4 text-right font-bold text-pitch-400">{row.total_points}</td>
                        <td className="py-3.5 px-4 text-right text-slate-200">{row.correct_predictions}</td>
                        <td className="py-3.5 px-4 text-right text-slate-300">{row.total_predictions}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
