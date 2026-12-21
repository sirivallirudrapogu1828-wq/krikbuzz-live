import React, { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Loader2, MessageSquare, Send, ShieldAlert } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useMatch } from '../context/MatchContext'
import { chatApi, extractErrorMessage } from '../services/api'
import { EmptyState, ErrorBanner } from '../components/StateViews'

function formatTime(iso) {
  if (!iso) return ''
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  } catch {
    return ''
  }
}

export default function FanChatPage() {
  const { user, isAuthenticated } = useAuth()
  const { chatMessages, wsStatus, setChatMessages, refreshChat } = useMatch()

  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [errorCode, setErrorCode] = useState(null)
  const bottomRef = useRef(null)

  useEffect(() => {
    refreshChat()
  }, [refreshChat])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [chatMessages.length])

  const handleSend = async (e) => {
    e.preventDefault()
    const trimmed = text.trim()
    if (!trimmed) return
    setError('')
    setErrorCode(null)
    setSending(true)
    try {
      const res = await chatApi.send('demo', trimmed)
      if (res?.message) {
        setChatMessages((prev) =>
          prev.some((m) => m.id === res.message.id) ? prev : [...prev, res.message]
        )
      }
      setText('')
    } catch (err) {
      const status = err?.response?.status
      setErrorCode(status || null)
      setError(extractErrorMessage(err, 'Failed to send message.'))
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-white sm:text-3xl flex items-center gap-2.5">
            <MessageSquare className="h-6 w-6 text-pitch-400" />
            Live Fan Chat
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Moderated by Gemini AI • Rate limit: 5 messages per 10 seconds.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-navy-700 bg-navy-900 px-3 py-1 text-xs font-semibold text-slate-300 capitalize">
          <span className={`h-2 w-2 rounded-full ${wsStatus === 'connected' ? 'bg-emerald-400' : 'bg-amber-400'}`} />
          {wsStatus}
        </span>
      </div>

      {/* Chat Panel */}
      <section className="card flex flex-col h-[540px] overflow-hidden">
        <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-3" aria-live="polite" aria-label="Chat messages">
          {chatMessages.length === 0 ? (
            <div className="py-12">
              <EmptyState
                title="Be the first to cheer!"
                description="Share reactions to every boundary and wicket. Messages are delivered in real time."
              />
            </div>
          ) : (
            chatMessages.map((msg) => {
              const mine = user?.id === msg.user_id
              return (
                <div
                  key={msg.id}
                  className={`flex flex-col ${mine ? 'items-end' : 'items-start'}`}
                >
                  <div
                    className={`max-w-[82%] rounded-2xl px-4 py-2.5 text-sm ${
                      mine
                        ? 'bg-pitch-500/20 border border-pitch-500/40 text-white'
                        : 'bg-navy-850 border border-navy-700 text-slate-100'
                    }`}
                  >
                    <div className="mb-1 flex items-center gap-2 text-[11px]">
                      <span className={`font-bold ${mine ? 'text-pitch-400' : 'text-sky-300'}`}>
                        {msg.username}
                      </span>
                      {msg.role === 'admin' && (
                        <span className="rounded bg-amber-500/20 px-1 py-0.5 text-[9px] font-bold uppercase text-amber-300">
                          Admin
                        </span>
                      )}
                      <span className="text-slate-500">{formatTime(msg.created_at)}</span>
                    </div>
                    <p className="break-words leading-relaxed">{msg.text}</p>
                  </div>
                </div>
              )
            })
          )}
          <div ref={bottomRef} />
        </div>

        {/* Composer */}
        <div className="border-t border-navy-800 bg-navy-950/70 p-4 space-y-3">
          {error && (
            <div className="flex items-start gap-2">
              {errorCode === 422 && <ShieldAlert className="mt-3 h-4 w-4 text-rose-400 shrink-0" />}
              <div className="flex-1">
                <ErrorBanner
                  message={
                    errorCode === 429
                      ? `Slow down! ${error}`
                      : errorCode === 422
                        ? error
                        : error
                  }
                />
              </div>
            </div>
          )}

          {!isAuthenticated ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-navy-700 bg-navy-900 px-4 py-3 text-sm text-slate-300">
              <span>Sign in to send messages in the live stadium chat.</span>
              <div className="flex gap-2">
                <Link to="/login" className="btn-secondary py-1.5 text-xs">Log in</Link>
                <Link to="/signup" className="btn-primary py-1.5 text-xs">Sign up</Link>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSend} className="flex gap-2.5">
              <label htmlFor="chat-input" className="sr-only">
                Type a chat message
              </label>
              <input
                id="chat-input"
                type="text"
                maxLength={400}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="What a fantastic shot! Share your reaction..."
                className="input-field flex-1"
              />
              <button type="submit" disabled={sending || !text.trim()} className="btn-primary px-5 shrink-0">
                {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                <span className="hidden sm:inline">Send</span>
              </button>
            </form>
          )}
        </div>
      </section>
    </div>
  )
}
