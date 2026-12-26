import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { fmtDay, fmtMonth, fmtUsd, movingAverage } from '../lib.js'

// Colour-blind friendly palette, one colour per service category.
const COLORS = ['#4e79a7', '#f28e2b', '#59a14f', '#b07aa1', '#e15759', '#76b7b2']

const axisStyle = { fontSize: 12, fill: 'currentColor' }
const compactUsd = (v) => (v >= 1000 ? `$${Math.round(v / 1000)}K` : `$${v}`)

export function CostByServiceChart({ rows, categories }) {
  return (
    <div className="card">
      <h2>Monthly cloud cost by service</h2>
      <ResponsiveContainer width="100%" height={320}>
        <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
          <XAxis dataKey="month" tick={axisStyle} />
          <YAxis tickFormatter={compactUsd} tick={axisStyle} />
          <Tooltip formatter={(v) => fmtUsd(v)} />
          <Legend />
          {categories.map((c, i) => (
            <Bar key={c} dataKey={c} stackId="cost" fill={COLORS[i % COLORS.length]} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function DailyCostChart({ daily }) {
  const average = movingAverage(daily.map((d) => d.effective_cost), 7)
  const rows = daily.map((d, i) => ({
    date: d.charge_date,
    cost: d.effective_cost,
    average: average[i],
  }))
  return (
    <div className="card">
      <h2>Daily cloud cost</h2>
      <ResponsiveContainer width="100%" height={320}>
        <LineChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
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

export function UnitCostChart({ monthly }) {
  const rows = monthly.map((m) => ({
    month: fmtMonth(m.billing_month),
    perThousand: m.cost_per_1k_transactions,
  }))
  return (
    <div className="card">
      <h2>Cost per 1,000 transactions</h2>
      <ResponsiveContainer width="100%" height={320}>
        <LineChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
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
