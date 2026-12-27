const PRESETS = [
  { id: 'last30', label: 'Last 30 days' },
  { id: 'last90', label: 'Last 90 days' },
  { id: 'all', label: 'All data' },
]

export default function Filters({
  dates, accounts, services, preset, range, accountIdx, selected,
  onPreset, onDate, onAccount, onToggleService, onReset,
}) {
  return (
    <section className="card filters" aria-label="Filters">
      <div className="filter-group">
        <span className="filter-title">Period</span>
        <div className="segmented" role="group" aria-label="Period presets">
          {PRESETS.map((p) => (
            <button key={p.id} type="button" aria-pressed={preset === p.id}
                    className={preset === p.id ? 'on' : ''} onClick={() => onPreset(p.id)}>
              {p.label}
            </button>
          ))}
        </div>
        <label>From
          <input type="date" value={dates[range.startIdx]} min={dates[0]} max={dates[dates.length - 1]}
                 onChange={(e) => onDate('start', e.target.value)} />
        </label>
        <label>To
          <input type="date" value={dates[range.endIdx]} min={dates[0]} max={dates[dates.length - 1]}
                 onChange={(e) => onDate('end', e.target.value)} />
        </label>
      </div>

      <div className="filter-group">
        <label className="filter-title" htmlFor="account-filter">Account</label>
        <select id="account-filter" value={accountIdx === null ? '' : String(accountIdx)}
                onChange={(e) => onAccount(e.target.value === '' ? null : Number(e.target.value))}>
          <option value="">All accounts</option>
          {accounts.map((a, i) => <option key={a} value={i}>{a}</option>)}
        </select>
      </div>

      <div className="filter-group">
        <span className="filter-title">Service</span>
        <div className="chips" role="group" aria-label="Service categories">
          {services.map((s, i) => (
            <button key={s} type="button" aria-pressed={selected.has(i)}
                    className={selected.has(i) ? 'chip on' : 'chip'} onClick={() => onToggleService(i)}>
              {s}
            </button>
          ))}
        </div>
      </div>

      <button type="button" className="reset" onClick={onReset}>Reset filters</button>
    </section>
  )
}
