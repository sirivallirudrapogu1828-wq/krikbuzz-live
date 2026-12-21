import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { buildWsUrl, chatApi, matchApi, predictionApi } from '../services/api'

const MatchContext = createContext(null)

export function MatchProvider({ children }) {
  const matchId = 'demo'
  const [scoreboard, setScoreboard] = useState(null)
  const [balls, setBalls] = useState([])
  const [chatMessages, setChatMessages] = useState([])
  const [leaderboard, setLeaderboard] = useState([])
  const [currentUserRank, setCurrentUserRank] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [wsStatus, setWsStatus] = useState('connecting') // connecting | connected | reconnecting | offline
  const [lastBallFlash, setLastBallFlash] = useState(null)
  const [wicketAlerts, setWicketAlerts] = useState(false)

  const lastSeqRef = useRef(0)
  const wsRef = useRef(null)
  const reconnectTimerRef = useRef(null)
  const reconnectAttemptRef = useRef(0)
  const wicketAlertsRef = useRef(false)
  const refreshTimerRef = useRef(null)
  const unmountedRef = useRef(false)

  useEffect(() => {
    wicketAlertsRef.current = wicketAlerts
  }, [wicketAlerts])

  const refreshScoreboard = useCallback(async () => {
    try {
      const sb = await matchApi.get(matchId)
      setScoreboard(sb)
      setError(null)
      if (typeof sb.last_seq === 'number' && sb.last_seq > lastSeqRef.current) {
        lastSeqRef.current = sb.last_seq
      }
      return sb
    } catch (err) {
      setError('Unable to reach live match server.')
      return null
    }
  }, [matchId])

  const refreshLeaderboard = useCallback(async () => {
    try {
      const res = await predictionApi.leaderboard(matchId)
      setLeaderboard(res.leaderboard || [])
      setCurrentUserRank(res.current_user || null)
    } catch {
      // Non-fatal
    }
  }, [matchId])

  const refreshChat = useCallback(async () => {
    try {
      const res = await chatApi.list(matchId, 80)
      setChatMessages(res.messages || [])
    } catch {
      // Non-fatal
    }
  }, [matchId])

  const scheduleScoreboardRefresh = useCallback(() => {
    if (refreshTimerRef.current) return
    refreshTimerRef.current = setTimeout(() => {
      refreshTimerRef.current = null
      refreshScoreboard()
    }, 120)
  }, [refreshScoreboard])

  const appendBall = useCallback(
    (ball) => {
      const seq = Number(ball.seq)
      if (seq > lastSeqRef.current) {
        lastSeqRef.current = seq
      }
      setBalls((prev) => {
        if (prev.some((b) => Number(b.seq) === seq)) {
          return prev
        }
        const next = [...prev, ball].sort((a, b) => Number(a.seq) - Number(b.seq))
        return next.slice(-250)
      })
      setLastBallFlash({ seq, runs: ball.runs, extra_type: ball.extra_type, wicket: ball.wicket, ts: Date.now() })

      if (ball.wicket && wicketAlertsRef.current && 'Notification' in window && Notification.permission === 'granted') {
        try {
          new Notification('WICKET on Krikbuzz Live!', {
            body: `${ball.batsman} is ${ball.wicket_type || 'out'} off ${ball.bowler} (Over ${ball.over}.${ball.ball})`,
            icon: '/icon.svg',
          })
        } catch {
          // Ignore browser notification errors
        }
      }

      scheduleScoreboardRefresh()
    },
    [scheduleScoreboardRefresh]
  )

  const toggleWicketAlerts = useCallback(async () => {
    if (!('Notification' in window)) return false
    if (wicketAlerts) {
      setWicketAlerts(false)
      return false
    }
    if (Notification.permission === 'granted') {
      setWicketAlerts(true)
      return true
    }
    const perm = await Notification.requestPermission()
    const ok = perm === 'granted'
    setWicketAlerts(ok)
    return ok
  }, [wicketAlerts])

  // Initial load
  useEffect(() => {
    unmountedRef.current = false
    let active = true

    async function init() {
      setLoading(true)
      try {
        const [sb, ballRes] = await Promise.all([
          matchApi.get(matchId),
          matchApi.balls(matchId, 0),
        ])
        if (!active) return
        setScoreboard(sb)
        const loaded = ballRes.balls || []
        setBalls(loaded)
        if (loaded.length > 0) {
          lastSeqRef.current = Number(loaded[loaded.length - 1].seq)
        }
        setError(null)
      } catch (err) {
        if (active) setError('Could not connect to Krikbuzz Live backend. Retrying...')
      } finally {
        if (active) setLoading(false)
      }
      refreshChat()
      refreshLeaderboard()
    }

    init()

    return () => {
      active = false
      unmountedRef.current = true
      if (refreshTimerRef.current) clearTimeout(refreshTimerRef.current)
    }
  }, [matchId, refreshChat, refreshLeaderboard])

  // Native WebSocket with automatic reconnect & missed-ball replay (since=<last_seq>)
  useEffect(() => {
    let pingInterval = null

    function connect(isReconnect = false) {
      if (unmountedRef.current) return
      setWsStatus(isReconnect ? 'reconnecting' : 'connecting')

      const url = buildWsUrl(matchId, lastSeqRef.current)
      let ws
      try {
        ws = new WebSocket(url)
      } catch {
        scheduleReconnect()
        return
      }
      wsRef.current = ws

      ws.onopen = () => {
        if (unmountedRef.current) {
          ws.close()
          return
        }
        reconnectAttemptRef.current = 0
        setWsStatus('connected')
        pingInterval = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'ping' }))
          }
        }, 25000)
      }

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data)
          if (msg.type === 'ball') {
            appendBall(msg)
          } else if (msg.type === 'commentary') {
            setBalls((prev) =>
              prev.map((b) =>
                Number(b.seq) === Number(msg.seq) ? { ...b, commentary: msg.commentary } : b
              )
            )
          } else if (msg.type === 'chat' && msg.message) {
            setChatMessages((prev) => {
              if (prev.some((m) => m.id === msg.message.id)) return prev
              return [...prev, msg.message].slice(-120)
            })
          } else if (msg.type === 'leaderboard') {
            if (Array.isArray(msg.leaderboard)) {
              setLeaderboard(msg.leaderboard)
            }
            refreshLeaderboard()
          } else if (msg.type === 'match_status') {
            scheduleScoreboardRefresh()
          }
        } catch {
          // Ignore malformed payloads
        }
      }

      ws.onerror = () => {
        ws.close()
      }

      ws.onclose = () => {
        if (pingInterval) {
          clearInterval(pingInterval)
          pingInterval = null
        }
        if (unmountedRef.current) return
        setWsStatus('reconnecting')
        scheduleReconnect()
      }
    }

    function scheduleReconnect() {
      if (unmountedRef.current) return
      const attempt = reconnectAttemptRef.current++
      const delay = Math.min(8000, 1000 * Math.pow(1.6, attempt))
      reconnectTimerRef.current = setTimeout(() => connect(true), delay)
    }

    connect(false)

    return () => {
      unmountedRef.current = true
      if (pingInterval) clearInterval(pingInterval)
      if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current)
      if (wsRef.current) wsRef.current.close()
    }
  }, [matchId, appendBall, refreshLeaderboard, scheduleScoreboardRefresh])

  const value = {
    matchId,
    scoreboard,
    balls,
    chatMessages,
    leaderboard,
    currentUserRank,
    loading,
    error,
    wsStatus,
    lastBallFlash,
    lastSeq: lastSeqRef.current,
    wicketAlerts,
    toggleWicketAlerts,
    refreshScoreboard,
    refreshLeaderboard,
    refreshChat,
    setChatMessages,
  }

  return <MatchContext.Provider value={value}>{children}</MatchContext.Provider>
}

export function useMatch() {
  const ctx = useContext(MatchContext)
  if (!ctx) throw new Error('useMatch must be used inside MatchProvider')
  return ctx
}
