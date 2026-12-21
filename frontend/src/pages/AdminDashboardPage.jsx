import React, { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  FastForward,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  StepForward,
  Users,
} from 'lucide-react'
import { adminApi, extractErrorMessage, matchApi } from '../services/api'
import { ErrorBanner, LoadingState } from '../components/StateViews'
import { useMatch } from '../context/MatchContext'

export default function AdminDashboardPage() {
  const { refreshScoreboard } = useMatch()
  const [overview, setOverview] = useState(null)
  const [users, setUsers] = useState([])
  const [chats, setChats] = useState([])
  const [preds, setPreds] = useState([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [tab, setTab] = useState('users')

  const loadAll = useCallback(async () => {
    setError('')
    try {
      const [ov, u, c, p] = await Promise.all([
        adminApi.overview(),
        adminApi.users(),
        adminApi.chat(),
        adminApi.predictions(),
      ])
      setOverview(ov)
      setUsers(u.users || [])
      setChats(c.messages || [])
      setPreds(p.predictions || [])
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load admin telemetry.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  const runSimAction = async (payload, label) => {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await matchApi.simulate('demo', payload)
      setNotice(`${label} succeeded.`)
      await Promise.all([loadAll(), refreshScoreboard()])
    } catch (err) {
      setError(extractErrorMessage(err, `${label} failed.`))
    } finally {
      setBusy(false)
    }
  }

  if (loading && !overview) {
    return <LoadingState message="Loading admin dashboard..." rows={4} />
  }

  const stats = overview?.stats || {}
  const sim = overview?.simulator || {}
  const sys = overview?.system || {}

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-white sm:text-3xl flex items-center gap-2.5">
            <ShieldCheck className="h-6 w-6 text-amber-400" />
            Admin Console
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Backend-verified admin telemetry, live simulator controls, and moderation logs.
          </p>
        </div>
        <button type="button" onClick={loadAll} className="btn-secondary">
          <RefreshCw className="h-4 w-4" /> Refresh Telemetry
        </button>
      </div>

      <ErrorBanner message={error} onRetry={loadAll} />
      {notice && (
        <div role="status" className="rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-4 py-2.5 text-sm text-emerald-200">
          {notice}
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {[
          { label: 'Users', value: stats.total_users ?? 0 },
          { label: 'Total Balls', value: stats.total_balls ?? 0 },
          { label: 'Predictions', value: stats.total_predictions ?? 0 },
          { label: 'Chat Messages', value: stats.total_chat_messages ?? 0 },
          { label: 'Live WS Clients', value: stats.active_ws_clients ?? 0 },
        ].map((k) => (
          <div key={k.label} className="card p-4">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">{k.label}</p>
            <p className="mt-1 font-display text-2xl font-bold text-white tabular-nums">{k.value}</p>
          </div>
        ))}
      </div>

      {/* Simulator Controls + System Health */}
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <section className="card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-lg font-bold text-white flex items-center gap-2">
              <Activity className="h-5 w-5 text-pitch-400" />
              Demo Simulator Controls
            </h2>
            <span
              className={`rounded-full px-3 py-1 text-xs font-bold uppercase ${
                sim.running
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                  : 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
              }`}
            >
              {sim.running ? `Running (${sim.interval_seconds}s)` : 'Paused'}
            </span>
          </div>

          <div className="flex flex-wrap gap-2.5">
            <button
              type="button"
              disabled={busy}
              onClick={() => runSimAction({ action: 'step', count: 1 }, 'Emit 1 ball')}
              className="btn-primary"
            >
              <StepForward className="h-4 w-4" /> Step +1 Ball
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => runSimAction({ action: 'step', count: 6 }, 'Emit 6 balls')}
              className="btn-secondary"
            >
              <FastForward className="h-4 w-4" /> Step +6 (Over)
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => runSimAction({ action: 'start' }, 'Resume simulator')}
              className="btn-secondary border-emerald-500/30 text-emerald-300"
            >
              <Play className="h-4 w-4" /> Start Auto
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => runSimAction({ action: 'pause' }, 'Pause simulator')}
              className="btn-secondary border-amber-500/30 text-amber-300"
            >
              <Pause className="h-4 w-4" /> Pause Auto
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => runSimAction({ action: 'reset' }, 'Reset match cycle')}
              className="btn-secondary border-rose-500/30 text-rose-300"
            >
              <RotateCcw className="h-4 w-4" /> New Cycle
            </button>
          </div>
        </section>

        <section className="card p-5 space-y-2.5 text-sm">
          <h2 className="font-display text-lg font-bold text-white mb-2">System Health</h2>
          <div className="flex justify-between border-b border-navy-800 pb-2">
            <span className="text-slate-400">Database Engine</span>
            <span className="font-semibold text-white uppercase">{sys.database_mode || '—'}</span>
          </div>
          <div className="flex justify-between border-b border-navy-800 pb-2">
            <span className="text-slate-400">Database Ping</span>
            <span className={sys.database_ok ? 'font-semibold text-emerald-400' : 'text-rose-400'}>
              {sys.database_ok ? 'Healthy' : 'Error'}
            </span>
          </div>
          <div className="flex justify-between border-b border-navy-800 pb-2">
            <span className="text-slate-400">Gemini API Key</span>
            <span className={sys.gemini_configured ? 'font-semibold text-emerald-400' : 'text-amber-300'}>
              {sys.gemini_configured ? 'Configured' : 'Fallback Active'}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Redis Pub/Sub</span>
            <span className={sys.redis_configured ? 'font-semibold text-emerald-400' : 'text-slate-400'}>
              {sys.redis_configured ? 'Enabled' : 'Single-Node'}
            </span>
          </div>
        </section>
      </div>

      {/* Data Inspector Tabs */}
      <section className="card overflow-hidden">
        <div className="flex flex-wrap gap-2 border-b border-navy-800 bg-navy-950/60 p-3">
          {[
            { key: 'users', label: `Users (${users.length})` },
            { key: 'predictions', label: `Predictions (${preds.length})` },
            { key: 'chat', label: `Chat Log (${chats.length})` },
          ].map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => setTab(t.key)}
              className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                tab === t.key ? 'bg-pitch-500 text-navy-950' : 'text-slate-300 hover:bg-navy-800'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="overflow-x-auto max-h-[380px] overflow-y-auto">
          {tab === 'users' && (
            <table className="w-full text-left text-sm">
              <thead className="bg-navy-950/70 text-xs text-slate-400 uppercase">
                <tr>
                  <th className="py-3 px-4">Name</th>
                  <th className="py-3 px-4">Email</th>
                  <th className="py-3 px-4">Role</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-800">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="py-3 px-4 font-medium text-white flex items-center gap-2">
                      <Users className="h-3.5 w-3.5 text-slate-500" />
                      {u.name}
                    </td>
                    <td className="py-3 px-4 text-slate-300">{u.email}</td>
                    <td className="py-3 px-4">
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase ${
                          u.role === 'admin'
                            ? 'bg-amber-500/20 text-amber-300'
                            : 'bg-pitch-500/15 text-pitch-400'
                        }`}
                      >
                        {u.role}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {tab === 'predictions' && (
            <table className="w-full text-left text-sm">
              <thead className="bg-navy-950/70 text-xs text-slate-400 uppercase">
                <tr>
                  <th className="py-3 px-4">User</th>
                  <th className="py-3 px-4">Target</th>
                  <th className="py-3 px-4">Pick</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Pts</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-800 tabular-nums">
                {preds.map((p) => (
                  <tr key={p.id}>
                    <td className="py-3 px-4 font-medium text-white">{p.username}</td>
                    <td className="py-3 px-4 text-slate-300">Inn {p.innings}, Ov {p.over}</td>
                    <td className="py-3 px-4 text-slate-200 font-semibold">{p.bucket}</td>
                    <td className="py-3 px-4 text-slate-300 capitalize">{p.status}</td>
                    <td className="py-3 px-4 text-right font-bold text-pitch-400">{p.points ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {tab === 'chat' && (
            <table className="w-full text-left text-sm">
              <thead className="bg-navy-950/70 text-xs text-slate-400 uppercase">
                <tr>
                  <th className="py-3 px-4">User</th>
                  <th className="py-3 px-4">Message</th>
                  <th className="py-3 px-4">Moderation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-800">
                {chats.map((m) => (
                  <tr key={m.id}>
                    <td className="py-3 px-4 font-medium text-white whitespace-nowrap">{m.username}</td>
                    <td className="py-3 px-4 text-slate-200">{m.text}</td>
                    <td className="py-3 px-4 text-xs text-slate-400">{m.moderation_provider}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </section>
    </div>
  )
}
