import React, { useMemo, useState } from 'react'
import { ListOrdered, Radio } from 'lucide-react'
import { useMatch } from '../context/MatchContext'
import BallChip from '../components/BallChip'
import { EmptyState, ErrorBanner, LoadingState } from '../components/StateViews'

const FILTERS = [
  { key: 'all', label: 'All Balls' },
  { key: 'boundary', label: '4s & 6s' },
  { key: 'wicket', label: 'Wickets' },
  { key: 'extra', label: 'Extras' },
]

export default function CommentaryPage() {
  const { balls, scoreboard, wsStatus, loading, error, refreshScoreboard } = useMatch()
  const [filter, setFilter] = useState('all')
  const [inningsFilter, setInningsFilter] = useState('all')

  const filtered = useMemo(() => {
    const rev = [...balls].reverse()
    return rev.filter((b) => {
      if (inningsFilter !== 'all' && String(b.innings) !== inningsFilter) return false
      if (filter === 'boundary') return b.runs === 4 || b.runs === 6
      if (filter === 'wicket') return Boolean(b.wicket)
      if (filter === 'extra') return !b.is_legal || b.extras > 0
      return true
    })
  }, [balls, filter, inningsFilter])

  if (loading && balls.length === 0) {
    return <LoadingState message="Loading ball-by-ball commentary..." rows={6} />
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white sm:text-3xl flex items-center gap-2.5">
            <ListOrdered className="h-6 w-6 text-pitch-400" />
            Ball-by-Ball Commentary
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Async Gemini AI commentary synced live with each delivery sequence.
          </p>
        </div>

        {scoreboard && (
          <div className="flex items-center gap-3 rounded-2xl border border-navy-700 bg-navy-900 px-4 py-2 text-sm tabular-nums">
            <Radio className={`h-4 w-4 ${wsStatus === 'connected' ? 'text-pitch-400' : 'text-amber-400'}`} />
            <span className="font-bold text-white">
              {scoreboard.runs}/{scoreboard.wickets}
            </span>
            <span className="text-slate-400">({scoreboard.overs} ov)</span>
          </div>
        )}
      </div>

      <ErrorBanner message={error} onRetry={refreshScoreboard} />

      {/* Filter bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter commentary by event">
          {FILTERS.map((f) => (
            <button
              key={f.key}
              type="button"
              onClick={() => setFilter(f.key)}
              className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                filter === f.key
                  ? 'bg-pitch-500 text-navy-950'
                  : 'border border-navy-700 bg-navy-900 text-slate-300 hover:border-pitch-500/40'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <select
          aria-label="Filter by innings"
          value={inningsFilter}
          onChange={(e) => setInningsFilter(e.target.value)}
          className="input-field w-auto py-2 text-xs"
        >
          <option value="all">All Innings</option>
          <option value="1">1st Innings</option>
          <option value="2">2nd Innings</option>
        </select>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          title="No matching deliveries"
          description="Try switching the filter or wait for upcoming deliveries from the live simulator."
        />
      ) : (
        <div className="space-y-3">
          {filtered.map((b) => (
            <article
              key={b.seq}
              className="card flex flex-col gap-3 p-4 sm:flex-row sm:items-start sm:gap-4"
            >
              <div className="flex items-center gap-3 sm:w-28 sm:flex-col sm:items-start sm:gap-1 shrink-0">
                <span className="font-display text-sm font-bold text-white tabular-nums">
                  {b.over}.{b.ball}
                </span>
                <BallChip ball={b} size="sm" />
                <span className="text-[10px] text-slate-500 tabular-nums">
                  Inn {b.innings} • #{b.seq}
                </span>
              </div>

              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
                  <span className="font-semibold text-pitch-400">{b.bowler}</span>
                  <span>to</span>
                  <span className="font-semibold text-slate-200">{b.batsman}</span>
                  {b.extra_type && (
                    <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-bold uppercase text-amber-300">
                      {b.extra_type.replace('_', ' ')}
                    </span>
                  )}
                  {b.wicket && (
                    <span className="rounded bg-rose-500/15 px-1.5 py-0.5 text-[10px] font-bold uppercase text-rose-300">
                      Wicket
                    </span>
                  )}
                </div>
                <p className="text-sm text-slate-100 leading-relaxed">
                  {b.commentary ? (
                    b.commentary
                  ) : (
                    <span className="italic text-slate-400">
                      Generating live AI commentary...
                    </span>
                  )}
                </p>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
