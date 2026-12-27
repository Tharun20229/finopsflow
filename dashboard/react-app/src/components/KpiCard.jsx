import { fmtPct, fmtUsd } from '../lib.js'

// For cost metrics, a rise is bad (red) and a fall is good (green).
// `comparison` is text such as "vs Oct 2, 2026 to Oct 31, 2026", or null when there is no earlier period.
export default function KpiCard({ kpi, comparison }) {
  const { label, note, value, digits, change } = kpi
  const available = value !== null && value !== undefined

  let direction = 'flat'
  if (change !== null && Math.abs(change) >= 0.0005) direction = change > 0 ? 'up' : 'down'
  const arrow = { up: '▲', down: '▼', flat: '●' }[direction]
  const words = { up: 'up', down: 'down', flat: 'unchanged' }[direction]

  let changeLine = null
  if (available && change !== null && comparison) {
    changeLine = (
      <div className={`kpi-change ${direction}`} aria-label={`${words} ${fmtPct(change)} ${comparison}`}>
        <span aria-hidden="true">{arrow}</span> {fmtPct(change)}
        <span className="kpi-vs"> {comparison}</span>
      </div>
    )
  } else if (available) {
    changeLine = <div className="kpi-change flat">No earlier period to compare</div>
  }

  return (
    <div className={`card kpi${available ? '' : ' kpi-off'}`} data-testid="kpi-card">
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{available ? fmtUsd(value, digits) : 'n/a'}</div>
      <div className="kpi-note">{note}</div>
      {changeLine}
    </div>
  )
}
