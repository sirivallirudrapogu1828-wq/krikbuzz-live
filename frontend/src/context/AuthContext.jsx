import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { authApi } from '../services/api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem('krikbuzz_token'))
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('krikbuzz_user')
      return saved ? JSON.parse(saved) : null
    } catch {
      return null
    }
  })
  const [loading, setLoading] = useState(Boolean(localStorage.getItem('krikbuzz_token')))

  const persistAuth = useCallback((newToken, newUser) => {
    localStorage.setItem('krikbuzz_token', newToken)
    localStorage.setItem('krikbuzz_user', JSON.stringify(newUser))
    setToken(newToken)
    setUser(newUser)
  }, [])

  const logout = useCallback(() => {
    localStorage.removeItem('krikbuzz_token')
    localStorage.removeItem('krikbuzz_user')
    setToken(null)
    setUser(null)
  }, [])

  useEffect(() => {
    let active = true
    if (!token) {
      setLoading(false)
      return
    }
    authApi
      .me()
      .then((res) => {
        if (active && res?.user) {
          setUser(res.user)
          localStorage.setItem('krikbuzz_user', JSON.stringify(res.user))
        }
      })
      .catch(() => {
        if (active) logout()
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [token, logout])

  const login = useCallback(
    async (email, password) => {
      const res = await authApi.login({ email, password })
      persistAuth(res.token, res.user)
      return res.user
    },
    [persistAuth]
  )

  const signup = useCallback(
    async (name, email, password) => {
      const res = await authApi.signup({ name, email, password })
      persistAuth(res.token, res.user)
      return res.user
    },
    [persistAuth]
  )

  const value = {
    user,
    token,
    loading,
    isAuthenticated: Boolean(user && token),
    isAdmin: user?.role === 'admin',
    login,
    signup,
    logout,
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
