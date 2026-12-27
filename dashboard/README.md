# FinOpsFlow dashboard

A React dashboard (Vite and Recharts) that shows cloud cost and unit economics.
It reads small JSON files exported from the dbt summary tables, never the 10M-row table.

## Run it

Needs Node.js 22.12 or newer (the LTS version from https://nodejs.org).

```
cd dashboard/react-app
npm install
npm run dev
```

Open the address it prints (usually http://localhost:5173).

## Refresh the data after the pipeline changes

From the project root, with the virtual environment active:

```
cd dbt_project
dbt build
cd ..
python dashboard/export_data.py
```

The exported files in `react-app/public/data/` are committed, so the dashboard runs
even without the database. The export checks that its totals match the source before writing.

## Checks

```
cd dashboard/react-app
npm test
npm run build
```

## What is on the page

**Filters**
- Period: Last 30 days (default), Last 90 days, All data, or a custom From and To date.
- Account: all accounts or one account.
- Service: switch service categories on or off.
- Reset filters.

**KPI cards.** Each compares the selected period with the period of the same length before it
(a rise in a cost is red, a fall is green). With All data there is no earlier period, so no comparison is shown.
The two per-user cards show "n/a" when an account or service filter is on, because users are not
split by account or service.

**Charts**
- Monthly cloud cost by service category (stacked bars).
- Daily cloud cost with a 7-day average.
- Cost per 1,000 transactions by month.
- Cost per Premium user per day, with the average user for comparison. It uses the date range only.

## Data files

- `facts.json`: cost, transactions and revenue per day, account and service category (57,588 rows, compact format).
  The filters work on this.
- `daily.json`: one row per day with total cost and user counts. The per-user metrics work on this.
- `meta.json`: data range and totals.

## Notes

- The data is synthetic. Users are generated from transactions, and cost per Premium user
  uses assumed tier weights (`tier_cost_weights` in `dbt_project/dbt_project.yml`).
- Average daily cost is used instead of the period total, so periods of different length compare fairly.
