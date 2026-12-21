import React, { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, Clock, Lock, Loader2, Target, Trophy } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useMatch } from '../context/MatchContext'
import { extractErrorMessage, predictionApi } from '../services/api'
import { EmptyState, ErrorBanner } from '../components/StateViews'

const BUCKETS = [
  { id: '0-5', label: '0–5 Runs', desc: 'Tight over / Wicket expected' },
  { id: '6-10', label: '6–10 Runs', desc: 'Balanced over' },
  { id: '11+', label: '11+ Runs', desc: 'Boundary blitz!' },
]

export default function PredictionsPage() {
  const { isAuthenticated } = useAuth()
  const { scoreboard, refreshLeaderboard } = useMatch()

  const [myPreds, setMyPreds] = useState([])
  const [selectedInnings, setSelectedInnings] = useState(1)
  const [selectedOver, setSelectedOver] = useState(2)
  const [selectedBucket, setSelectedBucket] = useState('6-10')
  const [submitting, setSubmitting] = useState(false)
  const [feedback, setFeedback] = useState(null)
  const [error, setError] = useState('')

  const maxOvers = scoreboard?.max_overs || 5
  const currentInnings = scoreboard?.current_innings || 1
  const activeInn = currentInnings === 2 ? scoreboard?.innings_2 : scoreboard?.innings_1
  const innBallsExist = activeInn ? activeInn.legal_balls > 0 || activeInn.extras > 0 : false
  const nextOpenOver = activeInn
    ? activeInn.balls_in_current_over > 0 || (activeInn.completed_overs === 0 && innBallsExist)
      ? activeInn.completed_overs + 2
      : activeInn.completed_overs + 1
    : 2

  // Default to the next open over
  useEffect(() => {
    if (!scoreboard) return
    if (nextOpenOver <= maxOvers) {
      setSelectedInnings(currentInnings)
      setSelectedOver(nextOpenOver)
    } else if (currentInnings === 1) {
      setSelectedInnings(2)
      setSelectedOver(1)
    }
  }, [currentInnings, nextOpenOver, maxOvers, scoreboard?.cycle])

  const loadMine = useCallback(async () => {
    if (!isAuthenticated) {
      setMyPreds([])
      return
    }
    try {
      const res = await predictionApi.mine('demo')
      setMyPreds(res.predictions || [])
    } catch {
      // Ignore
    }
  }, [isAuthenticated])

  useEffect(() => {
    loadMine()
  }, [loadMine, scoreboard?.completed_overs, scoreboard?.cycle])

  const isTargetLocked = (inn, ov) => {
    if (!scoreboard) return false
    if (scoreboard.status === 'completed') return true
    if (inn < currentInnings) return true
    if (inn === currentInnings && ov < nextOpenOver) return true
    return false
  }

  const alreadyPredicted = myPreds.some(
    (p) =>
      p.cycle === scoreboard?.cycle &&
      Number(p.innings) === Number(selectedInnings) &&
      Number(p.over) === Number(selectedOver)
  )

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setFeedback(null)
    setSubmitting(true)
    try {
      await predictionApi.submit('demo', {
        innings: Number(selectedInnings),
        over: Number(selectedOver),
        bucket: selectedBucket,
      })
      setFeedback(`Prediction locked in: Innings ${selectedInnings}, Over ${selectedOver} → ${selectedBucket} runs!`)
      await loadMine()
      refreshLeaderboard()
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not submit prediction.'))
    } finally {
      setSubmitting(false)
    }
  }

  const ballsLeftInCurrentOver = activeInn ? 6 - activeInn.balls_in_current_over : 6

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white sm:text-3xl flex items-center gap-2.5">
            <Target className="h-6 w-6 text-pitch-400" />
            Next-Over Predictions
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Exact bucket: <strong className="text-pitch-400">10 pts</strong> • Adjacent bucket:{' '}
            <strong className="text-amber-300">3 pts</strong> • Miss: 0 pts
          </p>
        </div>
        <Link to="/leaderboard" className="btn-secondary">
          <Trophy className="h-4 w-4 text-amber-400" /> View Leaderboard
        </Link>
      </div>

      {/* Live Lock Status Banner */}
      {scoreboard && (
        <div className="card flex flex-wrap items-center justify-between gap-3 border-pitch-500/30 bg-navy-900/90 px-5 py-3.5 text-sm">
          <div className="flex items-center gap-2.5">
            <Clock className="h-4 w-4 text-pitch-400" />
            <span className="text-slate-200">
              Live: <strong>Innings {currentInnings}</strong>, Over{' '}
              <strong>{scoreboard.current_over_number}</strong> ({scoreboard.overs} ov)
            </span>
          </div>
          <span className="rounded-full bg-pitch-500/15 border border-pitch-500/30 px-3 py-1 text-xs font-semibold text-pitch-400 tabular-nums">
            {ballsLeftInCurrentOver} legal ball{ballsLeftInCurrentOver !== 1 ? 's' : ''} until next over locks
          </span>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.1fr_1fr]">
        {/* Prediction Form */}
        <section className="card p-6">
          <h2 className="font-display text-lg font-bold text-white mb-4">Submit Your Prediction</h2>

          {!isAuthenticated ? (
            <EmptyState
              title="Sign in to play"
              description="Create a free fan account or log in to lock in over predictions and climb the live leaderboard."
              action={
                <div className="flex gap-2">
                  <Link to="/login" className="btn-secondary">Log in</Link>
                  <Link to="/signup" className="btn-primary">Sign up</Link>
                </div>
              }
            />
          ) : (
            <form onSubmit={handleSubmit} className="space-y-5">
              <ErrorBanner message={error} />
              {feedback && (
                <div role="status" className="flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-4 py-3 text-sm text-emerald-200">
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                  <span>{feedback}</span>
                </div>
              )}

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label htmlFor="pred-innings" className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-300">
                    Innings
                  </label>
                  <select
                    id="pred-innings"
                    value={selectedInnings}
                    onChange={(e) => setSelectedInnings(Number(e.target.value))}
                    className="input-field"
                  >
                    <option value={1}>Innings 1</option>
                    <option value={2}>Innings 2</option>
                  </select>
                </div>

                <div>
                  <label htmlFor="pred-over" className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-300">
                    Target Over
                  </label>
                  <select
                    id="pred-over"
                    value={selectedOver}
                    onChange={(e) => setSelectedOver(Number(e.target.value))}
                    className="input-field"
                  >
                    {Array.from({ length: maxOvers }, (_, i) => i + 1).map((ov) => {
                      const locked = isTargetLocked(selectedInnings, ov)
                      return (
                        <option key={ov} value={ov}>
                          Over {ov} {locked ? '(Locked)' : '(Open)'}
                        </option>
                      )
                    })}
                  </select>
                </div>
              </div>

              {/* Bucket Selector */}
              <fieldset className="space-y-2">
                <legend className="text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1">
                  Predicted Run Bucket
                </legend>
                <div className="grid gap-3 sm:grid-cols-3">
                  {BUCKETS.map((b) => {
                    const active = selectedBucket === b.id
                    return (
                      <button
                        key={b.id}
                        type="button"
                        onClick={() => setSelectedBucket(b.id)}
                        className={`rounded-xl border p-3.5 text-left transition ${
                          active
                            ? 'border-pitch-400 bg-pitch-500/15 shadow-[0_0_16px_rgba(16,185,129,0.2)]'
                            : 'border-navy-700 bg-navy-950/70 hover:border-navy-500'
                        }`}
                      >
                        <p className={`font-display text-base font-bold ${active ? 'text-pitch-400' : 'text-white'}`}>
                          {b.label}
                        </p>
                        <p className="mt-0.5 text-[11px] text-slate-400">{b.desc}</p>
                      </button>
                    )
                  })}
                </div>
              </fieldset>

              {isTargetLocked(selectedInnings, selectedOver) && (
                <div className="flex items-center gap-2 rounded-xl border border-amber-500/35 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200">
                  <Lock className="h-4 w-4 shrink-0" />
                  <span>This over is locked because it has already started or completed. Pick an upcoming over!</span>
                </div>
              )}

              {alreadyPredicted && (
                <div className="flex items-center gap-2 rounded-xl border border-sky-500/35 bg-sky-500/10 px-3.5 py-2.5 text-xs text-sky-200">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  <span>You already submitted a prediction for Innings {selectedInnings}, Over {selectedOver}.</span>
                </div>
              )}

              <button
                type="submit"
                disabled={submitting || isTargetLocked(selectedInnings, selectedOver) || alreadyPredicted}
                className="btn-primary w-full py-3"
              >
                {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Target className="h-4 w-4" />}
                {submitting ? 'Locking Prediction...' : 'Lock In Prediction'}
              </button>
            </form>
          )}
        </section>

        {/* My Predictions History */}
        <section className="card p-6">
          <h2 className="font-display text-lg font-bold text-white mb-4">Your Predictions</h2>
          {!isAuthenticated ? (
            <p className="text-sm text-slate-400">Sign in to view your prediction history and points.</p>
          ) : myPreds.length === 0 ? (
            <EmptyState
              title="No predictions yet"
              description="Submit a prediction for the next over to start earning leaderboard points."
            />
          ) : (
            <div className="space-y-2.5 max-h-[460px] overflow-y-auto pr-1">
              {myPreds.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-navy-800 bg-navy-950/70 p-3.5"
                >
                  <div>
                    <p className="text-sm font-semibold text-white">
                      Match #{p.cycle} • Inn {p.innings}, Over {p.over}
                    </p>
                    <p className="text-xs text-slate-400">
                      Pick: <span className="font-bold text-slate-200">{p.bucket}</span>
                      {p.status === 'scored' && (
                        <>
                          {' '}• Actual: <span className="font-bold text-white">{p.actual_runs}</span> ({p.actual_bucket})
                        </>
                      )}
                    </p>
                  </div>
                  {p.status === 'scored' ? (
                    <span
                      className={`rounded-full px-3 py-1 text-xs font-bold tabular-nums ${
                        p.points === 10
                          ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                          : p.points === 3
                            ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                            : 'bg-navy-800 text-slate-400 border border-navy-700'
                      }`}
                    >
                      +{p.points} pts
                    </span>
                  ) : (
                    <span className="rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 text-xs font-semibold text-sky-300">
                      Pending
                    </span>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
