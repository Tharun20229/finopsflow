import { render, screen } from '@testing-library/react'
import App from './App.jsx'

const sample = {
  meta: { first_date: '2026-10-01', last_date: '2026-11-30', total_cost: 6400, source_rows: 1000,
          service_categories: ['Compute', 'Storage'] },
  monthly: [
    { billing_month: '2026-10-01', days: 31, effective_cost: 3100, cost_per_1k_transactions: 1.5,
      cost_per_user: 0.1, cost_per_premium_user: 0.2, cost_per_revenue_dollar: 0.5 },
    { billing_month: '2026-11-01', days: 30, effective_cost: 3300, cost_per_1k_transactions: 1.65,
      cost_per_user: 0.11, cost_per_premium_user: 0.21, cost_per_revenue_dollar: 0.52 },
  ],
  daily: [
    { charge_date: '2026-11-01', effective_cost: 100 },
    { charge_date: '2026-11-02', effective_cost: 110 },
  ],
  service_monthly: [
    { billing_month: '2026-10-01', Compute: 2000, Storage: 1100 },
    { billing_month: '2026-11-01', Compute: 2100, Storage: 1200 },
  ],
}

afterEach(() => vi.restoreAllMocks())

it('shows the five KPI cards once the data has loaded', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    const name = String(url).split('/').pop().replace('.json', '')
    return { ok: true, json: async () => sample[name] }
  }))
  render(<App />)
  expect(await screen.findByText('Cost per Premium user')).toBeTruthy()
  expect(screen.getAllByTestId('kpi-card')).toHaveLength(5)
  expect(screen.getByText('Latest month: Nov 2026')).toBeTruthy()
})

it('explains how to fix a missing data file', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 404 })))
  render(<App />)
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('export_data.py')
})
