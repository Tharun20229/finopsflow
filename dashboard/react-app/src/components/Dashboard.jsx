import { useMemo, useState } from 'react'
import Filters from './Filters.jsx'
import KpiCard from './KpiCard.jsx'
import { CostByServiceChart, DailyCostChart, PremiumUserCostChart, UnitCostChart } from './Charts.jsx'
import {
  buildKpis, dailySeries, fmtMonth, fmtRange, fmtUsd, monthlySeries, premiumSeries,
  presetRange, previousRange, selectRows, summarize, userMetrics,
} from '../lib.js'

export default function Dashboard({ data }) {
  const { meta, facts, daily } = data
  const { dates, accounts, services } = facts
  const allServices = () => new Set(services.map((_, i) => i))

  const [preset, setPreset] = useState('last30')
  const [range, setRange] = useState(() => presetRange('last30', dates))
  const [accountIdx, setAccountIdx] = useState(null)
  const [selected, setSelected] = useState(allServices)

  const choosePreset = (id) => {
    setPreset(id)
    setRange(presetRange(id, dates))
  }
  const changeDate = (which, iso) => {
    const idx = dates.indexOf(iso)
    if (idx < 0) return
    setPreset('custom')
    setRange((r) => (which === 'start'
      ? { startIdx: idx, endIdx: Math.max(idx, r.endIdx) }
      : { startIdx: Math.min(idx, r.startIdx), endIdx: idx }))
  }
  const toggleService = (i) => setSelected((prev) => {
    const next = new Set(prev)
    if (next.has(i)) next.delete(i)
    else next.add(i)
    return next
  })
  const reset = () => {
    choosePreset('last30')
    setAccountIdx(null)
    setSelected(allServices())
  }

  const everyService = selected.size === services.length
  const serviceSet = everyService ? null : selected
  const filtered = accountIdx !== null || !everyService
  const dayCount = range.endIdx - range.startIdx + 1
  const prevRange = previousRange(range)

  const view = useMemo(() => {
    const rows = selectRows(facts.rows, { ...range, accountIdx, serviceSet })
    const prevRows = prevRange ? selectRows(facts.rows, { ...prevRange, accountIdx, serviceSet }) : null
    return {
      rows,
      current: summarize(rows, dayCount),
      previous: prevRows ? summarize(prevRows, dayCount) : null,
      daily: dailySeries(rows, range.startIdx, range.endIdx, dates),
      monthly: monthlySeries(rows, dates, services),
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [facts.rows, range, accountIdx, selected])

  const users = userMetrics(daily, range.startIdx, range.endIdx)
  const previousUsers = prevRange ? userMetrics(daily, prevRange.startIdx, prevRange.endIdx) : null
  const kpis = buildKpis({
    current: view.current, previous: view.previous, users, previousUsers, usersAvailable: !filtered,
  })
  const comparison = prevRange
    ? `vs ${fmtRange(dates[prevRange.startIdx], dates[prevRange.endIdx])}`
    : null

  return (
    <main className="page">
      <header className="header">
        <div>
          <h1>FinOpsFlow</h1>
          <p className="subtitle">Cloud cost intelligence and unit economics</p>
        </div>
        <p className="period">
          Data: {fmtMonth(meta.first_date)} to {fmtMonth(meta.last_date)} · {fmtUsd(meta.total_cost)} total ·{' '}
          {meta.source_rows.toLocaleString('en-US')} billing rows
        </p>
      </header>

      <Filters
        dates={dates} accounts={accounts} services={services} preset={preset} range={range}
        accountIdx={accountIdx} selected={selected}
        onPreset={choosePreset} onDate={changeDate} onAccount={setAccountIdx}
        onToggleService={toggleService} onReset={reset}
      />

      {selected.size === 0 ? (
        <p role="status" className="status">Select at least one service to see data.</p>
      ) : (
        <>
          <section aria-label="Key metrics">
            <h2 className="section-title">
              {fmtRange(dates[range.startIdx], dates[range.endIdx])} ({dayCount} {dayCount === 1 ? 'day' : 'days'})
            </h2>
            <div className="kpi-grid">
              {kpis.map((kpi) => <KpiCard key={kpi.key} kpi={kpi} comparison={comparison} />)}
            </div>
          </section>

          <section aria-label="Charts" className="chart-grid">
            <CostByServiceChart rows={view.monthly} services={services} selected={selected} />
            <DailyCostChart series={view.daily} />
            <UnitCostChart rows={view.monthly} />
            <PremiumUserCostChart series={premiumSeries(daily, range.startIdx, range.endIdx)} />
          </section>
        </>
      )}

      <footer className="footer">
        Data is synthetic. Users are generated from transactions, and cost per Premium user uses
        assumed tier weights (see docs). Per-user metrics ignore the account and service filters.
      </footer>
    </main>
  )
}
