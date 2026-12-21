import React from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { LoadingState } from './StateViews'

export default function ProtectedRoute({ children, requireAdmin = false }) {
  const { isAuthenticated, isAdmin, loading } = useAuth()
  const location = useLocation()

  if (loading) {
    return (
      <div className="py-12">
        <LoadingState message="Checking your session..." rows={2} />
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />
  }

  if (requireAdmin && !isAdmin) {
    return (
      <div className="card mx-auto mt-10 max-w-lg p-8 text-center">
        <h2 className="font-display text-xl font-bold text-white">Admin Access Required</h2>
        <p className="mt-2 text-sm text-slate-400">
          Your account has <span className="font-semibold text-pitch-400">fan</span> privileges. This
          area is restricted to administrators verified by the backend.
        </p>
      </div>
    )
  }

  return children
}
