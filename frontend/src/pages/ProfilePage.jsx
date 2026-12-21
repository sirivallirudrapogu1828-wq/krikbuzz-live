import React, { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { LogOut, ShieldCheck, Trophy, User } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useMatch } from '../context/MatchContext'
import { predictionApi } from '../services/api'

export default function ProfilePage() {
  const { user, isAdmin, logout } = useAuth()
  const { currentUserRank } = useMatch()
  const navigate = useNavigate()
  const [preds, setPreds] = useState([])

  useEffect(() => {
    predictionApi
      .mine('demo')
      .then((res) => setPreds(res.predictions || []))
      .catch(() => {})
  }, [])

  const scored = preds.filter((p) => p.status === 'scored')
  const totalPts = scored.reduce((sum, p) => sum + (p.points || 0), 0)
  const exactHits = scored.filter((p) => p.points === 10).length

  const handleLogout = () => {
    logout()
    navigate('/')
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div className="card p-6 sm:p-8 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-pitch-500/40 bg-pitch-500/15 text-pitch-400">
            <User className="h-8 w-8" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="font-display text-2xl font-bold text-white">{user?.name}</h1>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                  isAdmin
                    ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                    : 'bg-pitch-500/20 text-pitch-400 border border-pitch-500/40'
                }`}
              >
                {user?.role}
              </span>
            </div>
            <p className="text-sm text-slate-400">{user?.email}</p>
          </div>
        </div>

        <button type="button" onClick={handleLogout} className="btn-secondary text-rose-300 border-rose-500/30 hover:bg-rose-950/40">
          <LogOut className="h-4 w-4" /> Log out
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="card p-5 text-center">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Leaderboard Rank</p>
          <p className="mt-1 font-display text-3xl font-bold text-amber-400 tabular-nums">
            {currentUserRank ? `#${currentUserRank.rank}` : '—'}
          </p>
        </div>
        <div className="card p-5 text-center">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Total Points</p>
          <p className="mt-1 font-display text-3xl font-bold text-pitch-400 tabular-nums">{totalPts}</p>
        </div>
        <div className="card p-5 text-center">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Exact Predictions</p>
          <p className="mt-1 font-display text-3xl font-bold text-white tabular-nums">
            {exactHits} / {scored.length}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        <Link to="/predictions" className="btn-primary">
          <Trophy className="h-4 w-4" /> Predict Next Over
        </Link>
        {isAdmin && (
          <Link to="/admin" className="btn-secondary border-amber-500/40 text-amber-300">
            <ShieldCheck className="h-4 w-4" /> Open Admin Console
          </Link>
        )}
      </div>
    </div>
  )
}
