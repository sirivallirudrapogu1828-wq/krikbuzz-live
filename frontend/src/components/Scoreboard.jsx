import React from 'react'
import { Activity, Clock, Flame, Radio, Target } from 'lucide-react'
import BallChip from './BallChip'

function formatTime(iso) {
  if (!iso) return '—'
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  } catch {
    return '—'
  }
}

export default function Scoreboard({ scoreboard, wsStatus, compact = false }) {
  if (!scoreboard) return null

  const {
    title,
    venue,
    team_a,
    team_b,
    team_a_short,
    team_b_short,
    batting_team,
    bowling_team,
    current_innings,
    runs,
    wickets,
    overs,
    max_overs,
    run_rate,
    target,
    runs_needed,
    balls_remaining,
    required_run_rate,
    current_batsmen = [],
    current_bowler,
    current_over_balls = [],
    innings_1,
    status,
    result,
    last_updated,
    cycle,
  } = scoreboard

  const isLive = status === 'live'

  return (
    <section
      aria-label="Live match scoreboard"
      className="card relative overflow-hidden border-navy-700/80 bg-gradient-to-br from-navy-900 via-navy-850 to-navy-900 p-5 sm:p-6 shadow-2xl shadow-black/30"
    >
      {/* Subtle emerald top glow bar */}
      <div className="pointer-events-none absolute inset-x-0 top-0 h-0.5 bg-gradient-to-r from-transparent via-pitch-400 to-transparent opacity-80" />

      {/* Top meta strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-navy-700/60 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider ${
                isLive
                  ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/40'
                  : status === 'paused'
                    ? 'bg-amber-500/15 text-amber-300 border border-amber-500/40'
                    : 'bg-sky-500/15 text-sky-300 border border-sky-500/40'
              }`}
            >
              {isLive && <span className="live-dot" />}
              {status}
            </span>
            <span className="text-xs font-medium text-slate-400">
              {scoreboard.format} • Match #{cycle} • Innings {current_innings}
            </span>
          </div>
          <h2 className="mt-1.5 font-display text-lg font-bold text-white sm:text-xl">
            {title || `${team_a} vs ${team_b}`}
          </h2>
          {venue && <p className="text-xs text-slate-400">{venue}</p>}
        </div>

        <div className="flex items-center gap-3 text-xs text-slate-400">
          {wsStatus && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-navy-700 bg-navy-950/70 px-2.5 py-1">
              <Radio
                className={`h-3.5 w-3.5 ${
                  wsStatus === 'connected'
                    ? 'text-emerald-400'
                    : wsStatus === 'reconnecting'
                      ? 'text-amber-400 animate-pulse'
                      : 'text-slate-400'
                }`}
              />
              <span className="capitalize">{wsStatus}</span>
            </span>
          )}
          <span className="hidden items-center gap-1 sm:inline-flex">
            <Clock className="h-3.5 w-3.5" />
            {formatTime(last_updated)}
          </span>
        </div>
      </div>

      {/* Main score hero */}
      <div className="mt-5 grid gap-6 lg:grid-cols-[1.2fr_1fr] lg:items-center">
        <div>
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-pitch-500/40 bg-pitch-500/15 font-display text-sm font-bold text-pitch-400">
              {batting_team === team_a ? team_a_short : team_b_short}
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-200">{batting_team}</p>
              <p className="text-xs text-slate-400">vs {bowling_team}</p>
            </div>
          </div>

          <div className="mt-3 flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <p className="font-display text-5xl font-bold tracking-tight text-white tabular-nums sm:text-6xl">
              {runs}
              <span className="text-pitch-400">/</span>
              {wickets}
            </p>
            <span className="text-xl font-semibold text-slate-300 tabular-nums">
              ({overs} <span className="text-sm text-slate-400">/ {max_overs}.0 ov</span>)
            </span>
          </div>

          {/* Metrics pills */}
          <div className="mt-4 flex flex-wrap items-center gap-2.5 text-xs">
            <span className="inline-flex items-center gap-1.5 rounded-lg bg-navy-800/90 border border-navy-700 px-3 py-1.5 font-semibold text-slate-200 tabular-nums">
              <Activity className="h-3.5 w-3.5 text-pitch-400" />
              CRR: {run_rate?.toFixed ? run_rate.toFixed(2) : run_rate}
            </span>
            {current_innings === 2 && target != null && (
              <>
                <span className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500/10 border border-amber-500/30 px-3 py-1.5 font-semibold text-amber-300 tabular-nums">
                  <Target className="h-3.5 w-3.5" />
                  Target: {target}
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500/10 border border-sky-500/30 px-3 py-1.5 font-semibold text-sky-300 tabular-nums">
                  <Flame className="h-3.5 w-3.5" />
                  Need {runs_needed} in {balls_remaining}b (RRR {required_run_rate?.toFixed ? required_run_rate.toFixed(2) : required_run_rate})
                </span>
              </>
            )}
            {innings_1 && current_innings === 2 && (
              <span className="rounded-lg bg-navy-950/70 border border-navy-700/70 px-3 py-1.5 text-slate-300 tabular-nums">
                1st Inn: {team_a_short} {innings_1.runs}/{innings_1.wickets} ({innings_1.overs})
              </span>
            )}
          </div>

          {result && (
            <div className="mt-3 inline-flex items-center rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-2 text-sm font-semibold text-emerald-300">
              {result}
            </div>
          )}
        </div>

        {/* Crease summary */}
        {!compact && (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-1">
            <div className="rounded-xl border border-navy-700/70 bg-navy-950/60 p-3.5">
              <p className="mb-2 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                At the Crease
              </p>
              {current_batsmen.length === 0 ? (
                <p className="text-xs text-slate-400">Waiting for first delivery...</p>
              ) : (
                <div className="space-y-2">
                  {current_batsmen.map((bat, i) => (
                    <div key={bat.name} className="flex items-center justify-between text-sm">
                      <span className="font-medium text-white truncate pr-2">
                        {bat.name}
                        {i === 0 && <span className="ml-1 text-pitch-400">*</span>}
                      </span>
                      <span className="font-semibold tabular-nums text-slate-200 whitespace-nowrap">
                        {bat.runs}
                        <span className="ml-1 text-xs font-normal text-slate-400">({bat.balls})</span>
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-xl border border-navy-700/70 bg-navy-950/60 p-3.5">
              <p className="mb-2 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                Current Bowler
              </p>
              {current_bowler ? (
                <div className="flex items-center justify-between text-sm">
                  <span className="font-medium text-white truncate pr-2">{current_bowler.name}</span>
                  <span className="font-semibold tabular-nums text-slate-200 whitespace-nowrap">
                    {current_bowler.wickets}/{current_bowler.runs}
                    <span className="ml-1.5 text-xs font-normal text-slate-400">
                      ({current_bowler.overs} ov • Econ {current_bowler.economy})
                    </span>
                  </span>
                </div>
              ) : (
                <p className="text-xs text-slate-400">Assigning bowler...</p>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Current over ribbon */}
      <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-navy-700/60 pt-4">
        <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
          This Over ({scoreboard.current_over_number})
        </span>
        <div className="flex flex-wrap items-center gap-2">
          {current_over_balls.length === 0 ? (
            <span className="text-xs text-slate-500">New over about to begin...</span>
          ) : (
            current_over_balls.map((b) => <BallChip key={b.seq} ball={b} animate />)
          )}
        </div>
      </div>
    </section>
  )
}
