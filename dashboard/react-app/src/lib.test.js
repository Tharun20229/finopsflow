import { buildKpis, fmtMonth, fmtUsd, movingAverage, pctChange, toServiceChartRows } from './lib.js'

const monthly = [
  { billing_month: '2026-10-01', days: 31, effective_cost: 3100, cost_per_1k_transactions: 1.5,
    cost_per_user: 0.1, cost_per_premium_user: 0.2, cost_per_revenue_dollar: 0.5 },
  { billing_month: '2026-11-01', days: 30, effective_cost: 3300, cost_per_1k_transactions: 1.65,
    cost_per_user: 0.11, cost_per_premium_user: 0.2, cost_per_revenue_dollar: 0.5 },
]

describe('formatting', () => {
  it('formats dollars', () => {
    expect(fmtUsd(1234.5)).toBe('$1,235')
    expect(fmtUsd(0.0946, 3)).toBe('$0.095')
  })
  it('formats months without time zone drift', () => {
    expect(fmtMonth('2026-11-01')).toBe('Nov 2026')
    expect(fmtMonth('2025-12-01')).toBe('Dec 2025')
  })
})

describe('pctChange', () => {
  it('returns the relative change', () => {
    expect(pctChange(110, 100)).toBeCloseTo(0.1)
    expect(pctChange(90, 100)).toBeCloseTo(-0.1)
  })
  it('returns null when there is nothing to compare with', () => {
    expect(pctChange(5, 0)).toBeNull()
    expect(pctChange(5, null)).toBeNull()
  })
})

describe('movingAverage', () => {
  it('uses a trailing window and partial windows at the start', () => {
    expect(movingAverage([2, 4, 6, 8], 2)).toEqual([2, 3, 5, 7])
  })
})

describe('buildKpis', () => {
  it('compares the latest month with the one before', () => {
    const kpis = buildKpis(monthly)
    expect(kpis).toHaveLength(5)
    const byKey = Object.fromEntries(kpis.map((k) => [k.key, k]))
    expect(byKey.cost_per_1k_transactions.change).toBeCloseTo(0.1)
    expect(byKey.cost_per_premium_user.change).toBeCloseTo(0)
  })
  it('shows cost per day so 30 and 31 day months compare fairly', () => {
    const k = buildKpis(monthly).find((x) => x.key === 'avg_daily_cost')
    expect(k.value).toBeCloseTo(110)
    expect(k.previous).toBeCloseTo(100)
    expect(k.change).toBeCloseTo(0.1)
  })
  it('returns nothing when there are fewer than two months', () => {
    expect(buildKpis([monthly[0]])).toEqual([])
  })
})

describe('toServiceChartRows', () => {
  it('adds a month label and keeps the values', () => {
    const rows = toServiceChartRows([{ billing_month: '2026-11-01', Compute: 5 }])
    expect(rows[0]).toMatchObject({ month: 'Nov 2026', Compute: 5 })
  })
})
