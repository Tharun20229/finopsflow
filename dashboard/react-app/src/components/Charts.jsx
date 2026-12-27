import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { fmtDay, fmtUsd, movingAverage } from '../lib.js'

// Colour-blind friendly palette, one fixed colour per service category.
const COLORS = ['#4e79a7', '#f28e2b', '#59a14f', '#b07aa1', '#e15759', '#76b7b2']

const axisStyle = { fontSize: 12, fill: 'currentColor' }
const compactUsd = (v) => (v >= 1000 ? `$${Math.round(v / 1000)}K` : `$${v}`)
const margin = { top: 8, right: 8, left: 0, bottom: 0 }

export function CostByServiceChart({ rows, services, selected }) {
  return (
    <div className="card">
      <h2>Monthly cloud cost by service</h2>
      <ResponsiveContainer width="100%" height={320}>
        <BarChart data={rows} margin={margin}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis dataKey="month" tick={axisStyle} />
          <YAxis tickFormatter={compactUsd} tick={axisStyle} />
          <Tooltip formatter={(v) => fmtUsd(v)} />
          <Legend />
          {services.map((name, i) => (selected.has(i)
            ? <Bar key={name} dataKey={name} stackId="cost" fill={COLORS[i % COLORS.length]} />
            : null))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function DailyCostChart({ series }) {
  const average = movingAverage(series.map((d) => d.cost), 7)
  const rows = series.map((d, i) => ({ date: d.date, cost: d.cost, average: average[i] }))
  return (
    <div className="card">
      <h2>Daily cloud cost</h2>
      <ResponsiveContainer width="100%" height={320}>
        <LineChart data={rows} margin={margin}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis dataKey="date" tickFormatter={fmtDay} tick={axisStyle} minTickGap={40} />
          <YAxis tickFormatter={compactUsd} tick={axisStyle} domain={['auto', 'auto']} />
          <Tooltip formatter={(v) => fmtUsd(v)} labelFormatter={fmtDay} />
          <Legend />
          <Line type="monotone" dataKey="cost" name="Daily cost" stroke="#9aa5b1" dot={false} strokeWidth={1} />
          <Line type="monotone" dataKey="average" name="7-day average" stroke="#4e79a7" dot={false} strokeWidth={2.5} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export function UnitCostChart({ rows }) {
  return (
    <div className="card">
      <h2>Cost per 1,000 transactions</h2>
      <ResponsiveContainer width="100%" height={320}>
        <LineChart data={rows} margin={margin}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis dataKey="month" tick={axisStyle} />
          <YAxis tickFormatter={(v) => `$${v.toFixed(2)}`} tick={axisStyle} domain={['auto', 'auto']} />
          <Tooltip formatter={(v) => fmtUsd(v, 3)} />
          <Line type="monotone" dataKey="perThousand" name="Cost per 1K transactions"
                stroke="#e15759" strokeWidth={2.5} dot={{ r: 3 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export function PremiumUserCostChart({ series }) {
  return (
    <div className="card">
      <h2>Cost per Premium user (per day)</h2>
      <ResponsiveContainer width="100%" height={320}>
        <LineChart data={series} margin={margin}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis dataKey="date" tickFormatter={fmtDay} tick={axisStyle} minTickGap={40} />
          <YAxis tickFormatter={(v) => `$${v.toFixed(2)}`} tick={axisStyle} domain={['auto', 'auto']} />
          <Tooltip formatter={(v) => fmtUsd(v, 3)} labelFormatter={fmtDay} />
          <Legend />
          <Line type="monotone" dataKey="perPremium" name="Premium user, daily" stroke="#b9a3cf"
                dot={false} strokeWidth={1} />
          <Line type="monotone" dataKey="perPremiumAvg" name="Premium user, 7-day average" stroke="#8e44ad"
                dot={false} strokeWidth={2.5} />
          <Line type="monotone" dataKey="perUserAvg" name="All users, 7-day average" stroke="#4e79a7"
                dot={false} strokeWidth={2.5} />
        </LineChart>
      </ResponsiveContainer>
      <p className="chart-note">
        Uses the date range only. Users are not split by account or service, so those filters do not apply here.
      </p>
    </div>
  )
}
