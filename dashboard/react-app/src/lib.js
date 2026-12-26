// Pure helper functions for the dashboard. They have no React in them, so they are easy to test.

export function fmtUsd(value, digits = 0) {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value)
}

export function fmtPct(fraction, digits = 1) {
  return `${(Math.abs(fraction) * 100).toFixed(digits)}%`
}

// '2026-11-01' -> 'Nov 2026'
export function fmtMonth(iso) {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-US', {
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

// '2026-11-24' -> 'Nov 24'
export function fmtDay(iso) {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  })
}

// Relative change as a fraction (0.05 = +5%). Null when there is no usable previous value.
export function pctChange(current, previous) {
  if (previous === null || previous === undefined || previous === 0) return null
  return (current - previous) / previous
}

// Trailing average. The first points use as many days as are available.
export function movingAverage(values, window = 7) {
  return values.map((_, i) => {
    const slice = values.slice(Math.max(0, i - window + 1), i + 1)
    return slice.reduce((sum, v) => sum + v, 0) / slice.length
  })
}

// KPI cards compare the latest month with the month before it.
// Total cost is shown per day, so a 30-day and a 31-day month compare fairly.
export function buildKpis(monthly) {
  if (monthly.length < 2) return []
  const latest = monthly[monthly.length - 1]
  const previous = monthly[monthly.length - 2]
  const perDay = (m) => m.effective_cost / m.days

  const defs = [
    { key: 'avg_daily_cost', label: 'Avg daily cloud cost', digits: 0, note: 'all services',
      get: perDay },
    { key: 'cost_per_1k_transactions', label: 'Cost per 1K transactions', digits: 3,
      note: 'compute, storage, data and network', get: (m) => m.cost_per_1k_transactions },
    { key: 'cost_per_user', label: 'Cost per active user', digits: 3, note: 'per user per day',
      get: (m) => m.cost_per_user },
    { key: 'cost_per_premium_user', label: 'Cost per Premium user', digits: 3, note: 'per user per day',
      get: (m) => m.cost_per_premium_user },
    { key: 'cost_per_revenue_dollar', label: 'Cloud cost per $1 revenue', digits: 3, note: 'cost / revenue',
      get: (m) => m.cost_per_revenue_dollar },
  ]

  return defs.map((d) => {
    const value = d.get(latest)
    const before = d.get(previous)
    return {
      key: d.key,
      label: d.label,
      note: d.note,
      digits: d.digits,
      value,
      previous: before,
      change: pctChange(value, before),
      month: latest.billing_month,
      previousMonth: previous.billing_month,
    }
  })
}

// Wide rows ({billing_month, Compute, Storage, ...}) -> chart rows with a readable month label.
export function toServiceChartRows(rows) {
  return rows.map((row) => ({ ...row, month: fmtMonth(row.billing_month) }))
}
