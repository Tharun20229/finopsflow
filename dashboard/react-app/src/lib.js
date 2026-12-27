// Pure helper functions for the dashboard. They have no React in them, so they are easy to test.
//
// The filters work on "fact rows": [day index, account index, service index, cost, transactions, revenue].
// Day, account and service numbers point into the lists in facts.json.

// ---- formatting ---------------------------------------------------------------------------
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

const utc = (iso) => new Date(`${iso}T00:00:00Z`)

// '2026-11-01' -> 'Nov 2026'
export function fmtMonth(iso) {
  return utc(iso).toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' })
}

// '2026-11-24' -> 'Nov 24'
export function fmtDay(iso) {
  return utc(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' })
}

// '2026-11-24' -> 'Nov 24, 2026'
export function fmtDate(iso) {
  return utc(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
}

export function fmtRange(startIso, endIso) {
  return `${fmtDate(startIso)} to ${fmtDate(endIso)}`
}

// ---- small maths --------------------------------------------------------------------------
// Relative change as a fraction (0.05 = +5%). Null when there is no usable previous value.
export function pctChange(current, previous) {
  if (current === null || current === undefined) return null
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

// ---- date ranges --------------------------------------------------------------------------
export function presetRange(preset, dates) {
  const last = dates.length - 1
  if (preset === 'last30') return { startIdx: Math.max(0, last - 29), endIdx: last }
  if (preset === 'last90') return { startIdx: Math.max(0, last - 89), endIdx: last }
  return { startIdx: 0, endIdx: last }
}

// The period of the same length right before this one, or null if the data does not go back that far.
export function previousRange({ startIdx, endIdx }) {
  const length = endIdx - startIdx + 1
  const prevStart = startIdx - length
  if (prevStart < 0) return null
  return { startIdx: prevStart, endIdx: startIdx - 1 }
}

// ---- filtering and summing ------------------------------------------------------------------
export function selectRows(rows, { startIdx, endIdx, accountIdx = null, serviceSet = null }) {
  return rows.filter(
    ([day, account, service]) =>
      day >= startIdx &&
      day <= endIdx &&
      (accountIdx === null || account === accountIdx) &&
      (serviceSet === null || serviceSet.has(service)),
  )
}

export function summarize(rows, dayCount) {
  let cost = 0
  let transactions = 0
  let revenue = 0
  for (const row of rows) {
    cost += row[3]
    transactions += row[4]
    revenue += row[5]
  }
  return {
    cost,
    transactions,
    revenue,
    avgDailyCost: dayCount > 0 ? cost / dayCount : 0,
    costPer1k: transactions > 0 ? (cost / transactions) * 1000 : null,
    costPerRevenue: revenue > 0 ? cost / revenue : null,
  }
}

// Per-user costs are ratios of sums (total cost / total user-days), never averages of daily ratios.
// Users are not split by account or service, so these use the whole-company daily table.
export function userMetrics(daily, startIdx, endIdx) {
  let cost = 0
  let users = 0
  let premiumCost = 0
  let premiumUsers = 0
  for (const day of daily.slice(startIdx, endIdx + 1)) {
    cost += day.effective_cost
    users += day.active_users
    premiumCost += day.premium_cost
    premiumUsers += day.premium_users
  }
  return {
    costPerUser: users > 0 ? cost / users : null,
    costPerPremiumUser: premiumUsers > 0 ? premiumCost / premiumUsers : null,
  }
}

// ---- chart series ---------------------------------------------------------------------------
export function dailySeries(rows, startIdx, endIdx, dates) {
  const series = []
  for (let i = startIdx; i <= endIdx; i += 1) series.push({ date: dates[i], cost: 0 })
  for (const row of rows) series[row[0] - startIdx].cost += row[3]
  return series
}

// One entry per month in the data that the rows touch: cost per service (for stacked bars),
// plus total cost, transactions and cost per 1,000 transactions.
export function monthlySeries(rows, dates, services) {
  const byMonth = new Map()
  for (const row of rows) {
    const key = dates[row[0]].slice(0, 7)
    if (!byMonth.has(key)) {
      const entry = { monthKey: key, month: fmtMonth(`${key}-01`), cost: 0, transactions: 0 }
      for (const name of services) entry[name] = 0
      byMonth.set(key, entry)
    }
    const entry = byMonth.get(key)
    entry.cost += row[3]
    entry.transactions += row[4]
    entry[services[row[2]]] += row[3]
  }
  return [...byMonth.values()]
    .sort((a, b) => a.monthKey.localeCompare(b.monthKey))
    .map((e) => ({ ...e, perThousand: e.transactions > 0 ? (e.cost / e.transactions) * 1000 : null }))
}

// Daily cost per user and per Premium user, with 7-day averages.
export function premiumSeries(daily, startIdx, endIdx) {
  const slice = daily.slice(startIdx, endIdx + 1)
  const perUser = slice.map((d) => (d.active_users > 0 ? d.effective_cost / d.active_users : null))
  const perPremium = slice.map((d) => (d.premium_users > 0 ? d.premium_cost / d.premium_users : null))
  const avgUser = movingAverage(perUser.map((v) => v ?? 0), 7)
  const avgPremium = movingAverage(perPremium.map((v) => v ?? 0), 7)
  return slice.map((d, i) => ({
    date: d.charge_date,
    perPremium: perPremium[i],
    perUserAvg: avgUser[i],
    perPremiumAvg: avgPremium[i],
  }))
}

// ---- KPI cards ------------------------------------------------------------------------------
// Compares the selected period with the period of the same length before it.
// Per-user KPIs are switched off when an account or service filter is on, because
// users are not split by account or service.
export function buildKpis({ current, previous, users, previousUsers, usersAvailable }) {
  const change = (value, before) => pctChange(value, before)
  const unavailable = 'Not split by account or service'

  return [
    { key: 'avg_daily_cost', label: 'Avg daily cloud cost', digits: 0, note: 'selected filters',
      value: current.avgDailyCost,
      change: previous ? change(current.avgDailyCost, previous.avgDailyCost) : null },
    { key: 'cost_per_1k_transactions', label: 'Cost per 1K transactions', digits: 3, note: 'cost / transactions',
      value: current.costPer1k,
      change: previous ? change(current.costPer1k, previous.costPer1k) : null },
    { key: 'cost_per_revenue_dollar', label: 'Cloud cost per $1 revenue', digits: 3, note: 'cost / revenue',
      value: current.costPerRevenue,
      change: previous ? change(current.costPerRevenue, previous.costPerRevenue) : null },
    { key: 'cost_per_user', label: 'Cost per active user', digits: 3,
      note: usersAvailable ? 'per user per day' : unavailable,
      value: usersAvailable ? users.costPerUser : null,
      change: usersAvailable && previousUsers ? change(users.costPerUser, previousUsers.costPerUser) : null },
    { key: 'cost_per_premium_user', label: 'Cost per Premium user', digits: 3,
      note: usersAvailable ? 'per user per day' : unavailable,
      value: usersAvailable ? users.costPerPremiumUser : null,
      change: usersAvailable && previousUsers
        ? change(users.costPerPremiumUser, previousUsers.costPerPremiumUser) : null },
  ]
}
