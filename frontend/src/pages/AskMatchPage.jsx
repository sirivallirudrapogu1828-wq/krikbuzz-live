import React, { useState } from 'react'
import { Bot, Loader2, Send, ShieldCheck, Sparkles, User } from 'lucide-react'
import { aiApi, extractErrorMessage } from '../services/api'
import { ErrorBanner } from '../components/StateViews'

const SUGGESTED_QUESTIONS = [
  'Who is the top scorer?',
  'What is the current score?',
  'How many wickets have fallen?',
  'What is the current run rate?',
  'How many fours and sixes?',
  'Who is the current bowler?',
  'What happened in the last over?',
]

export default function AskMatchPage() {
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState([
    {
      id: 'welcome',
      role: 'assistant',
      text: 'Ask me anything about the live match! Every answer is grounded strictly in real statistics retrieved from MongoDB.',
      provider: 'guardrail',
    },
  ])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const sendQuestion = async (qText) => {
    const trimmed = qText.trim()
    if (!trimmed || loading) return
    setError('')
    const userMsg = { id: `u-${Date.now()}`, role: 'user', text: trimmed }
    setMessages((prev) => [...prev, userMsg])
    setQuestion('')
    setLoading(true)

    try {
      const res = await aiApi.ask('demo', trimmed)
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          text: res.answer,
          provider: res.provider,
          stats_used: res.stats_used,
        },
      ])
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to query Ask the Match AI.'))
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = (e) => {
    e.preventDefault()
    sendQuestion(question)
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-white sm:text-3xl flex items-center gap-2.5">
            <Sparkles className="h-6 w-6 text-pitch-400" />
            Ask the Match AI
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Powered by Google Gemini with strict MongoDB fact-grounding — zero hallucinated stats.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/35 bg-emerald-500/10 px-3 py-1 text-xs font-semibold text-emerald-300">
          <ShieldCheck className="h-3.5 w-3.5" />
          DB-Grounded Guardrails
        </span>
      </div>

      {/* Quick Prompts */}
      <div className="flex flex-wrap gap-2">
        {SUGGESTED_QUESTIONS.map((q) => (
          <button
            key={q}
            type="button"
            disabled={loading}
            onClick={() => sendQuestion(q)}
            className="rounded-full border border-navy-700 bg-navy-900 px-3.5 py-1.5 text-xs font-medium text-slate-200 transition hover:border-pitch-500/50 hover:text-pitch-400 disabled:opacity-50"
          >
            {q}
          </button>
        ))}
      </div>

      {/* Chat Thread */}
      <section className="card flex flex-col h-[480px] overflow-hidden">
        <div className="flex-1 overflow-y-auto p-5 space-y-4" aria-live="polite">
          {messages.map((m) => (
            <div
              key={m.id}
              className={`flex items-start gap-3 ${m.role === 'user' ? 'flex-row-reverse' : ''}`}
            >
              <div
                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border ${
                  m.role === 'user'
                    ? 'bg-sky-500/20 border-sky-400/40 text-sky-300'
                    : 'bg-pitch-500/20 border-pitch-400/40 text-pitch-400'
                }`}
              >
                {m.role === 'user' ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
              </div>

              <div
                className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                  m.role === 'user'
                    ? 'bg-sky-500/15 border border-sky-500/30 text-white'
                    : 'bg-navy-850 border border-navy-700 text-slate-100'
                }`}
              >
                <p>{m.text}</p>
                {m.stats_used && (
                  <p className="mt-2 border-t border-navy-700/70 pt-1.5 text-[11px] text-slate-400 tabular-nums">
                    Verified snapshot: {m.stats_used.innings ? `Inn ${m.stats_used.innings} ` : ''}
                    {m.stats_used.score} ({m.stats_used.overs} ov, CRR {m.stats_used.run_rate})
                    {m.stats_used.innings_1_score ? ` • Inn 1: ${m.stats_used.innings_1_score}` : ''}
                    {' '}• Source: {m.provider}
                  </p>
                )}
              </div>
            </div>
          ))}

          {loading && (
            <div className="flex items-center gap-2 text-xs text-slate-400">
              <Loader2 className="h-4 w-4 animate-spin text-pitch-400" />
              Retrieving live stats from MongoDB & verifying answer...
            </div>
          )}
        </div>

        <div className="border-t border-navy-800 bg-navy-950/70 p-4 space-y-2.5">
          <ErrorBanner message={error} />
          <form onSubmit={handleSubmit} className="flex gap-2.5">
            <label htmlFor="ask-input" className="sr-only">
              Ask a question about the match
            </label>
            <input
              id="ask-input"
              type="text"
              maxLength={300}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask e.g. 'Who is the top scorer?' or 'What is the current run rate?'"
              className="input-field flex-1"
            />
            <button type="submit" disabled={loading || !question.trim()} className="btn-primary px-5 shrink-0">
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              <span className="hidden sm:inline">Ask</span>
            </button>
          </form>
        </div>
      </section>
    </div>
  )
}
