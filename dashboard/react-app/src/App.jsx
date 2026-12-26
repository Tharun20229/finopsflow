import { useEffect, useState } from 'react'
import KpiCard from './components/KpiCard.jsx'
import { CostByServiceChart, DailyCostChart, UnitCostChart } from './components/Charts.jsx'
import { buildKpis, fmtMonth, fmtUsd, toServiceChartRows } from './lib.js'

const FILES = ['meta', 'monthly', 'daily', 'service_monthly']

async function loadJson(name) {
  const response = await fetch(`${import.meta.env.BASE_URL}data/${name}.json`)
  if (!response.ok) throw new Error(`Could not load ${name}.json (${response.status})`)
  return response.json()
}

export default function App() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    Promise.all(FILES.map(loadJson))
      .then(([meta, monthly, daily, service]) => setData({ meta, monthly, daily, service }))
      .catch((err) => setError(err.message))
  }, [])

  if (error) {
    return (
      <main className="page">
        <p role="alert" className="status">
          {error}. Run <code>python dashboard/export_data.py</code> from the project root.
        </p>
      </main>
    )
  }
  if (!data) {
    return <main className="page"><p className="status">Loading dashboard data…</p></main>
  }

  const { meta, monthly, daily, service } = data
  const kpis = buildKpis(monthly)
  const latest = monthly[monthly.length - 1]

  return (
    <main className="page">
      <header className="header">
        <div>
          <h1>FinOpsFlow</h1>
          <p className="subtitle">Cloud cost intelligence and unit economics</p>
        </div>
        <p className="period">
          {fmtMonth(meta.first_date)} to {fmtMonth(meta.last_date)} · {fmtUsd(meta.total_cost)} total ·{' '}
          {meta.source_rows.toLocaleString('en-US')} billing rows
        </p>
      </header>

      <section aria-label="Key metrics">
        <h2 className="section-title">Latest month: {fmtMonth(latest.billing_month)}</h2>
        <div className="kpi-grid">
          {kpis.map((kpi) => <KpiCard key={kpi.key} kpi={kpi} />)}
        </div>
      </section>

      <section aria-label="Charts" className="chart-grid">
        <CostByServiceChart rows={toServiceChartRows(service)} categories={meta.service_categories} />
        <DailyCostChart daily={daily} />
        <UnitCostChart monthly={monthly} />
      </section>

      <footer className="footer">
        Data is synthetic. Users are generated from transactions, and cost per Premium user uses
        assumed tier weights (see docs).
      </footer>
    </main>
  )
}
