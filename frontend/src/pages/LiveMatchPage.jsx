import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { MessageSquare, Sparkles, Target, Zap } from 'lucide-react'
import { useMatch } from '../context/MatchContext'
import { matchApi } from '../services/api'
import Scoreboard from '../components/Scoreboard'
import BallChip from '../components/BallChip'
import { ErrorBanner, LoadingState } from '../components/StateViews'

export default function LiveMatchPage() {
  const { scoreboard, balls, wsStatus, loading, error, refreshScoreboard } = useMatch()
  const [activeTab, setActiveTab] = useState('innings_1')
  const [summary, setSummary] = useState(null)

  useEffect(() => {
    if (scoreboard?.current_innings === 2) {
      setActiveTab('innings_2')
    }
  }, [scoreboard?.current_innings])

  useEffect(() => {
    let active = true
    matchApi
      .summary('demo')
      .then((res) => {
        if (active) setSummary(res)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [scoreboard?.last_seq])

  if (loading && !scoreboard) {
    return <LoadingState message="Connecting to live match centre..." rows={5} />
  }

  const innData = activeTab === 'innings_2' ? scoreboard?.innings_2 : scoreboard?.innings_1
  const recentBalls = [...balls].reverse().slice(0, 8)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-white sm:text-3xl">
            Live Match Centre
          </h1>
          <p className="text-sm text-slate-400">
            Authoritative scoreboard calculated live from stored MongoDB deliveries.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/predictions" className="btn-primary py-2 text-xs">
            <Target className="h-3.5 w-3.5" /> Predict Over
          </Link>
          <Link to="/chat" className="btn-secondary py-2 text-xs">
            <MessageSquare className="h-3.5 w-3.5" /> Fan Chat
          </Link>
          <Link to="/ask" className="btn-secondary py-2 text-xs">
            <Sparkles className="h-3.5 w-3.5 text-pitch-400" /> Ask AI
          </Link>
        </div>
      </div>

      <ErrorBanner message={error} onRetry={refreshScoreboard} />

      {scoreboard && <Scoreboard scoreboard={scoreboard} wsStatus={wsStatus} />}

      {/* AI 3-Highlight Summary (Good-to-have) */}
      {summary?.highlights?.length > 0 && (
        <section className="card border-pitch-500/25 bg-gradient-to-r from-navy-900 to-navy-850 p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-display text-base font-bold text-white flex items-center gap-2">
              <Zap className="h-4 w-4 text-pitch-400" />
              Match Pulse — 3 Key Highlights
            </h2>
            <span className="rounded-full border border-pitch-500/30 bg-pitch-500/10 px-2.5 py-0.5 text-[10px] font-bold uppercase text-pitch-400">
              Verified DB
            </span>
          </div>
          <ul className="grid gap-3 md:grid-cols-3">
            {summary.highlights.map((h, i) => (
              <li
                key={i}
                className="rounded-xl border border-navy-700/70 bg-navy-950/60 p-3.5 text-sm text-slate-200"
              >
                <span className="mr-2 font-bold text-pitch-400">0{i + 1}.</span>
                {h}
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="grid gap-6 xl:grid-cols-[1.4fr_1fr]">
        {/* Full Scorecard Tabs */}
        <section className="card p-5 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-display text-lg font-bold text-white">Full Scorecard</h2>
            <div className="inline-flex rounded-xl border border-navy-700 bg-navy-950 p-1">
              <button
                type="button"
                onClick={() => setActiveTab('innings_1')}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  activeTab === 'innings_1'
                    ? 'bg-pitch-500 text-navy-950'
                    : 'text-slate-300 hover:text-white'
                }`}
              >
                {scoreboard?.team_a_short || 'INN 1'} Innings
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('innings_2')}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  activeTab === 'innings_2'
                    ? 'bg-pitch-500 text-navy-950'
                    : 'text-slate-300 hover:text-white'
                }`}
              >
                {scoreboard?.team_b_short || 'INN 2'} Innings
              </button>
            </div>
          </div>

          {!innData || (innData.legal_balls === 0 && innData.extras === 0) ? (
            <p className="py-8 text-center text-sm text-slate-400">
              This innings has not started yet.
            </p>
          ) : (
            <div className="space-y-6">
              {/* Batting Table */}
              <div>
                <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-400">
                  Batting — {innData.batting_team} ({innData.runs}/{innData.wickets}, {innData.overs} ov)
                </h3>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-navy-700 text-xs text-slate-400">
                      <tr>
                        <th className="py-2 pr-3 font-semibold">Batter</th>
                        <th className="py-2 px-2 text-right font-semibold">R</th>
                        <th className="py-2 px-2 text-right font-semibold">B</th>
                        <th className="py-2 px-2 text-right font-semibold">4s</th>
                        <th className="py-2 px-2 text-right font-semibold">6s</th>
                        <th className="py-2 pl-2 text-right font-semibold">SR</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-navy-800/80 tabular-nums">
                      {innData.batting_card.map((b) => (
                        <tr key={b.name} className="hover:bg-navy-800/40">
                          <td className="py-2.5 pr-3">
                            <p className="font-medium text-white">
                              {b.name}
                              {!b.out && <span className="ml-1 text-pitch-400">*</span>}
                            </p>
                            <p className="text-[11px] text-slate-400">{b.dismissal}</p>
                          </td>
                          <td className="py-2.5 px-2 text-right font-bold text-white">{b.runs}</td>
                          <td className="py-2.5 px-2 text-right text-slate-300">{b.balls}</td>
                          <td className="py-2.5 px-2 text-right text-slate-300">{b.fours}</td>
                          <td className="py-2.5 px-2 text-right text-slate-300">{b.sixes}</td>
                          <td className="py-2.5 pl-2 text-right text-slate-300">{b.strike_rate.toFixed(1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="mt-2 text-xs text-slate-400">
                  Extras: <strong className="text-slate-200">{innData.extras}</strong> (WD {innData.wides}, NB {innData.no_balls})
                </p>
              </div>

              {/* Bowling Table */}
              <div>
                <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-400">
                  Bowling — {innData.bowling_team}
                </h3>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-navy-700 text-xs text-slate-400">
                      <tr>
                        <th className="py-2 pr-3 font-semibold">Bowler</th>
                        <th className="py-2 px-2 text-right font-semibold">O</th>
                        <th className="py-2 px-2 text-right font-semibold">R</th>
                        <th className="py-2 px-2 text-right font-semibold">W</th>
                        <th className="py-2 pl-2 text-right font-semibold">Econ</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-navy-800/80 tabular-nums">
                      {innData.bowling_card.map((bw) => (
                        <tr key={bw.name} className="hover:bg-navy-800/40">
                          <td className="py-2.5 pr-3 font-medium text-white">{bw.name}</td>
                          <td className="py-2.5 px-2 text-right text-slate-300">{bw.overs}</td>
                          <td className="py-2.5 px-2 text-right text-slate-300">{bw.runs}</td>
                          <td className="py-2.5 px-2 text-right font-bold text-pitch-400">{bw.wickets}</td>
                          <td className="py-2.5 pl-2 text-right text-slate-300">{bw.economy.toFixed(2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Fall of Wickets */}
              {innData.fall_of_wickets?.length > 0 && (
                <div>
                  <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-400">
                    Fall of Wickets
                  </h3>
                  <div className="flex flex-wrap gap-2">
                    {innData.fall_of_wickets.map((f) => (
                      <span
                        key={`${f.wicket}-${f.batsman}`}
                        className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-xs text-rose-200 tabular-nums"
                      >
                        {f.wicket}-{f.runs} ({f.batsman}, {f.overs})
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>

        {/* Live Ball Feed */}
        <section className="card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-lg font-bold text-white">Live Feed</h2>
            <Link to="/commentary" className="text-xs font-semibold text-pitch-400 hover:underline">
              See all →
            </Link>
          </div>
          <div className="space-y-3 max-h-[580px] overflow-y-auto pr-1">
            {recentBalls.map((b) => (
              <div
                key={b.seq}
                className="rounded-xl border border-navy-800 bg-navy-950/70 p-3.5 animate-ball-in"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <BallChip ball={b} size="sm" />
                    <span className="text-xs font-bold text-slate-200 tabular-nums">
                      Ov {b.over}.{b.ball}
                    </span>
                  </div>
                  <span className="text-[11px] text-slate-500 tabular-nums">seq #{b.seq}</span>
                </div>
                <p className="mt-2 text-sm text-slate-200">
                  {b.commentary || 'AI commentary arriving...'}
                </p>
                <p className="mt-1 text-[11px] text-slate-400">
                  {b.bowler} → {b.batsman}
                </p>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}
