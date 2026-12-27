import { fireEvent, render, screen, within } from '@testing-library/react'
import App from './App.jsx'

const sample = {
  meta: { first_date: '2026-01-01', last_date: '2026-01-04', total_cost: 100, source_rows: 1000 },
  facts: {
    dates: ['2026-01-01', '2026-01-02', '2026-01-03', '2026-01-04'],
    accounts: ['ACC-1', 'ACC-2'],
    services: ['Compute', 'Storage'],
    rows: [
      [0, 0, 0, 10, 100, 20], [1, 0, 0, 20, 200, 40], [2, 1, 1, 30, 300, 60], [3, 1, 0, 40, 400, 80],
    ],
  },
  daily: [
    { charge_date: '2026-01-01', effective_cost: 10, active_users: 5, premium_cost: 4, premium_users: 1 },
    { charge_date: '2026-01-02', effective_cost: 20, active_users: 5, premium_cost: 8, premium_users: 1 },
    { charge_date: '2026-01-03', effective_cost: 30, active_users: 5, premium_cost: 12, premium_users: 1 },
    { charge_date: '2026-01-04', effective_cost: 40, active_users: 5, premium_cost: 16, premium_users: 1 },
  ],
}

function mockFetch() {
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    const name = String(url).split('/').pop().replace('.json', '')
    return { ok: true, json: async () => sample[name] }
  }))
}

afterEach(() => vi.restoreAllMocks())

it('shows the filters and five KPI cards once the data has loaded', async () => {
  mockFetch()
  render(<App />)
  expect(await screen.findByText('Cost per Premium user')).toBeTruthy()
  expect(screen.getAllByTestId('kpi-card')).toHaveLength(5)
  expect(screen.getByRole('button', { name: 'Last 30 days' })).toBeTruthy()
  expect(screen.getByLabelText('Account')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Compute' }).getAttribute('aria-pressed')).toBe('true')
  expect(screen.getByText('Cost per Premium user (per day)')).toBeTruthy()
})

it('turns the per-user KPIs off when an account is chosen', async () => {
  mockFetch()
  render(<App />)
  await screen.findByText('Cost per Premium user')
  expect(screen.queryAllByText('n/a')).toHaveLength(0)
  fireEvent.change(screen.getByLabelText('Account'), { target: { value: '1' } })
  expect(screen.getAllByText('n/a')).toHaveLength(2)
})

it('shows a message when every service is switched off, and reset brings the data back', async () => {
  mockFetch()
  render(<App />)
  await screen.findByText('Cost per Premium user')
  fireEvent.click(screen.getByRole('button', { name: 'Compute' }))
  fireEvent.click(screen.getByRole('button', { name: 'Storage' }))
  expect(screen.getByText('Select at least one service to see data.')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Reset filters' }))
  expect(screen.getAllByTestId('kpi-card')).toHaveLength(5)
  expect(screen.getByRole('button', { name: 'Compute' }).getAttribute('aria-pressed')).toBe('true')
})

it('shows the average daily cost for the selected period', async () => {
  mockFetch()
  render(<App />)
  await screen.findByText('Cost per Premium user')
  const card = screen.getByText('Avg daily cloud cost').closest('[data-testid="kpi-card"]')
  expect(within(card).getByText('$25')).toBeTruthy() // (10+20+30+40) / 4 days
  expect(within(card).getByText('No earlier period to compare')).toBeTruthy()
})

it('explains how to fix a missing data file', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 404 })))
  render(<App />)
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('export_data.py')
})
