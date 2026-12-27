import {
  buildKpis, dailySeries, fmtMonth, fmtRange, fmtUsd, monthlySeries, movingAverage, pctChange,
  premiumSeries, presetRange, previousRange, selectRows, summarize, userMetrics,
} from './lib.js'

const dates = ['2026-01-01', '2026-01-02', '2026-01-03', '2026-02-01']
const services = ['Compute', 'Storage']
// [day, account, service, cost, transactions, revenue]
const rows = [
  [0, 0, 0, 10, 100, 20],
  [0, 1, 1, 5, 50, 10],
  [1, 0, 0, 20, 200, 40],
  [3, 0, 1, 8, 80, 16],
]
const daily = [
  { charge_date: '2026-01-01', effective_cost: 100, active_users: 10, premium_cost: 40, premium_users: 2 },
  { charge_date: '2026-01-02', effective_cost: 100, active_users: 40, premium_cost: 30, premium_users: 6 },
]

describe('formatting', () => {
  it('formats dollars', () => {
    expect(fmtUsd(1234.5)).toBe('$1,235')
    expect(fmtUsd(0.0946, 3)).toBe('$0.095')
  })
  it('formats months and ranges without time zone drift', () => {
    expect(fmtMonth('2026-11-01')).toBe('Nov 2026')
    expect(fmtRange('2026-11-01', '2026-11-30')).toBe('Nov 1, 2026 to Nov 30, 2026')
  })
})

describe('pctChange and movingAverage', () => {
  it('returns the relative change', () => {
    expect(pctChange(110, 100)).toBeCloseTo(0.1)
    expect(pctChange(90, 100)).toBeCloseTo(-0.1)
  })
  it('returns null when there is nothing to compare', () => {
    expect(pctChange(5, 0)).toBeNull()
    expect(pctChange(5, null)).toBeNull()
    expect(pctChange(null, 5)).toBeNull()
  })
  it('uses a trailing window with partial windows at the start', () => {
    expect(movingAverage([2, 4, 6, 8], 2)).toEqual([2, 3, 5, 7])
  })
})

describe('date ranges', () => {
  const year = Array.from({ length: 365 }, (_, i) => `d${i}`)
  it('builds presets that end on the last day', () => {
    expect(presetRange('last30', year)).toEqual({ startIdx: 335, endIdx: 364 })
    expect(presetRange('last90', year)).toEqual({ startIdx: 275, endIdx: 364 })
    expect(presetRange('all', year)).toEqual({ startIdx: 0, endIdx: 364 })
  })
  it('does not start before the first day', () => {
    expect(presetRange('last30', ['a', 'b', 'c'])).toEqual({ startIdx: 0, endIdx: 2 })
  })
  it('finds the period of the same length before', () => {
    expect(previousRange({ startIdx: 30, endIdx: 59 })).toEqual({ startIdx: 0, endIdx: 29 })
  })
  it('returns null when the data does not go back far enough', () => {
    expect(previousRange({ startIdx: 0, endIdx: 29 })).toBeNull()
    expect(previousRange({ startIdx: 10, endIdx: 39 })).toBeNull()
  })
})

describe('selectRows', () => {
  it('filters by date range', () => {
    expect(selectRows(rows, { startIdx: 1, endIdx: 3 })).toHaveLength(2)
  })
  it('filters by account', () => {
    expect(selectRows(rows, { startIdx: 0, endIdx: 3, accountIdx: 1 })).toEqual([rows[1]])
  })
  it('filters by service', () => {
    const out = selectRows(rows, { startIdx: 0, endIdx: 3, serviceSet: new Set([1]) })
    expect(out).toEqual([rows[1], rows[3]])
  })
  it('combines all filters and can return nothing', () => {
    expect(selectRows(rows, { startIdx: 0, endIdx: 3, accountIdx: 1, serviceSet: new Set([0]) })).toEqual([])
  })
})

describe('summarize', () => {
  it('adds up cost, transactions and revenue and derives the ratios', () => {
    const s = summarize(rows, 4)
    expect(s.cost).toBe(43)
    expect(s.avgDailyCost).toBeCloseTo(10.75)
    expect(s.costPer1k).toBeCloseTo((43 / 430) * 1000)
    expect(s.costPerRevenue).toBeCloseTo(43 / 86)
  })
  it('returns null ratios when there is nothing to divide by', () => {
    const s = summarize([], 4)
    expect(s.cost).toBe(0)
    expect(s.costPer1k).toBeNull()
    expect(s.costPerRevenue).toBeNull()
  })
})

describe('userMetrics', () => {
  it('divides total cost by total user-days, not an average of daily ratios', () => {
    const u = userMetrics(daily, 0, 1)
    expect(u.costPerUser).toBeCloseTo(200 / 50) // an average of daily ratios would give 6.25
    expect(u.costPerPremiumUser).toBeCloseTo(70 / 8) // an average of daily ratios would give 12.5
  })
  it('respects the date range', () => {
    expect(userMetrics(daily, 1, 1).costPerUser).toBeCloseTo(2.5)
  })
})

describe('series', () => {
  it('fills days with no cost with zero', () => {
    const s = dailySeries(rows, 0, 3, dates)
    expect(s.map((d) => d.cost)).toEqual([15, 20, 0, 8])
    expect(s[3].date).toBe('2026-02-01')
  })
  it('groups by month with a cost per service and cost per 1K transactions', () => {
    const m = monthlySeries(rows, dates, services)
    expect(m).toHaveLength(2)
    expect(m[0]).toMatchObject({ month: 'Jan 2026', Compute: 30, Storage: 5, cost: 35, transactions: 350 })
    expect(m[0].perThousand).toBeCloseTo(100)
    expect(m[1]).toMatchObject({ month: 'Feb 2026', Compute: 0, Storage: 8 })
  })
  it('builds the Premium user series with a 7-day average', () => {
    const s = premiumSeries(daily, 0, 1)
    expect(s[0].perPremium).toBeCloseTo(20)
    expect(s[1].perPremium).toBeCloseTo(5)
    expect(s[1].perPremiumAvg).toBeCloseTo(12.5)
    expect(s[1].perUserAvg).toBeCloseTo((10 + 2.5) / 2)
  })
})

describe('buildKpis', () => {
  const current = { avgDailyCost: 110, costPer1k: 1.65, costPerRevenue: 0.5 }
  const previous = { avgDailyCost: 100, costPer1k: 1.5, costPerRevenue: 0.5 }
  const users = { costPerUser: 0.11, costPerPremiumUser: 0.25 }
  const previousUsers = { costPerUser: 0.1, costPerPremiumUser: 0.25 }

  it('compares with the previous period', () => {
    const kpis = buildKpis({ current, previous, users, previousUsers, usersAvailable: true })
    const by = Object.fromEntries(kpis.map((k) => [k.key, k]))
    expect(kpis).toHaveLength(5)
    expect(by.avg_daily_cost.change).toBeCloseTo(0.1)
    expect(by.cost_per_user.change).toBeCloseTo(0.1)
    expect(by.cost_per_premium_user.change).toBeCloseTo(0)
  })
  it('has no change values when there is no earlier period', () => {
    const kpis = buildKpis({ current, previous: null, users, previousUsers: null, usersAvailable: true })
    expect(kpis.every((k) => k.change === null)).toBe(true)
  })
  it('switches the per-user KPIs off when an account or service filter is on', () => {
    const kpis = buildKpis({ current, previous, users, previousUsers, usersAvailable: false })
    const by = Object.fromEntries(kpis.map((k) => [k.key, k]))
    expect(by.cost_per_user.value).toBeNull()
    expect(by.cost_per_premium_user.value).toBeNull()
    expect(by.avg_daily_cost.value).toBe(110)
  })
})
