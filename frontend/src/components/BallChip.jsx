import React from 'react'

export function getBallLabel(ball) {
  if (ball.wicket) return 'W'
  if (ball.extra_type === 'wide') return ball.runs > 0 ? `${ball.runs + ball.extras}WD` : 'WD'
  if (ball.extra_type === 'no_ball') return ball.runs > 0 ? `${ball.runs}NB` : 'NB'
  return String(ball.runs ?? 0)
}

export function getBallStyle(ball) {
  if (ball.wicket) return 'bg-rose-500/20 text-rose-300 border-rose-500/50 shadow-[0_0_12px_rgba(244,63,94,0.25)]'
  if (ball.runs === 6) return 'bg-violet-500/25 text-violet-200 border-violet-400/60 shadow-[0_0_12px_rgba(167,139,250,0.25)]'
  if (ball.runs === 4) return 'bg-emerald-500/25 text-emerald-300 border-emerald-400/60 shadow-[0_0_12px_rgba(16,185,129,0.2)]'
  if (ball.extra_type === 'wide' || ball.extra_type === 'no_ball') return 'bg-amber-500/20 text-amber-300 border-amber-400/50'
  if (ball.runs === 0) return 'bg-navy-800 text-slate-300 border-navy-600'
  return 'bg-sky-500/15 text-sky-200 border-sky-400/40'
}

export default function BallChip({ ball, size = 'md', animate = false }) {
  const sizeClass =
    size === 'sm'
      ? 'h-7 min-w-[28px] px-1.5 text-[11px]'
      : size === 'lg'
        ? 'h-10 min-w-[40px] px-2.5 text-sm'
        : 'h-8 min-w-[32px] px-2 text-xs'

  const label = getBallLabel(ball)
  const desc = ball.wicket
    ? `Wicket! ${ball.batsman} out`
    : `${ball.runs} runs${ball.extra_type ? ` (${ball.extra_type})` : ''}`

  return (
    <span
      title={`Over ${ball.over}.${ball.ball} — ${desc}`}
      aria-label={`Ball ${ball.over}.${ball.ball}: ${desc}`}
      className={`inline-flex items-center justify-center rounded-full border font-bold tabular-nums tracking-tight ${sizeClass} ${getBallStyle(ball)} ${animate ? 'animate-ball-in' : ''}`}
    >
      {label}
    </span>
  )
}
