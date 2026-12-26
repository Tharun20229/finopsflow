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
even without the database.

## Checks

```
cd dashboard/react-app
npm test
npm run build
```

## What is on the page

- Five KPI cards for the latest month, each compared with the month before
  (a rise in a cost is red, a fall is green).
- Monthly cloud cost by service category (stacked bars).
- Daily cloud cost with a 7-day average.
- Cost per 1,000 transactions by month.

## Notes

- The data is synthetic. Users are generated from transactions, and cost per Premium user
  uses assumed tier weights (`tier_cost_weights` in `dbt_project/dbt_project.yml`).
- Average daily cost is used instead of monthly total, so 30 and 31 day months compare fairly.
