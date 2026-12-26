import { fmtMonth, fmtPct, fmtUsd } from '../lib.js'

// For cost metrics, a rise is bad (red) and a fall is good (green).
export default function KpiCard({ kpi }) {
  const { label, note, value, digits, change, previousMonth } = kpi
  let direction = 'flat'
  if (change !== null && Math.abs(change) >= 0.0005) direction = change > 0 ? 'up' : 'down'

  const arrow = { up: '▲', down: '▼', flat: '●' }[direction]
  const words = { up: 'up', down: 'down', flat: 'unchanged' }[direction]
  const changeText = change === null ? 'no comparison' : fmtPct(change)

  return (
    <div className="card kpi" data-testid="kpi-card">
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{fmtUsd(value, digits)}</div>
      <div className="kpi-note">{note}</div>
      <div
        className={`kpi-change ${direction}`}
        aria-label={`${words} ${changeText} versus ${fmtMonth(previousMonth)}`}
      >
        <span aria-hidden="true">{arrow}</span> {changeText}
        <span className="kpi-vs"> vs {fmtMonth(previousMonth)}</span>
      </div>
    </div>
  )
}
