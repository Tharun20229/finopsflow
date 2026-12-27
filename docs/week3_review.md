# Week 3 review: FinOpsFlow (Days 11 to 15)

## What the review shows

| Requirement | Evidence | How to show it |
|---|---|---|
| Daily Active Users joined to cost | `daily_unit_economics`, `monthly_unit_economics` | `dbt build`, then query the tables |
| Shared costs allocated across departments, total unchanged | `department_cost_allocation` and its balance tests | `dbt test`, point at `assert_allocated_total_equals_actual` |
| Cost per user and per Premium user | `daily_user_unit_cost` | Query one day, for example 2026-11-24 |
| Dashboard with filters and Cost per Premium User | React dashboard in `dashboard/react-app` | `npm run dev`, then use the filters |
| Dashboard numbers equal the database | Filter check against SQL on the 10M-row table | `npm test` and the SQL comparison |

## Demo order (about 10 minutes)

1. **Unit economics:** cost per 1K transactions rises from $1.62 (Jan 2026) to $1.84 (Nov 2026).
2. **Allocation:** about 22% of cost is shared (Databases and Networking). It is split across departments in proportion to direct spend, and every day balances to the cent.
3. **Cost per user:** answer the CFO question for one day (24 Nov 2026: one Premium user cost $0.236).
4. **Dashboard:** show the five KPI cards, then the filters: last 30 days, one account, two services. Point out that the per-user cards switch to "n/a" because users are not split by account or service.
5. **Trust:** say that the dashboard was checked against SQL on the full 10M rows.

## Things to say honestly

- The Daily Active Users data is synthetic and derived from transactions (about 55 per user), so total users stay almost flat.
- Cost per Premium user depends on assumed tier weights (Free 1, Pro 2, Premium 4). The weights are a setting in `dbt_project.yml`, and they set the Premium-to-average ratio.
- Which services count as shared is an assumption (Databases and Networking), also a setting.
- Proportional allocation puts more shared cost on the departments with the largest direct spend.
- The per-user metrics ignore the account and service filters, because users are not split by account or service. The dashboard says so on the page.

## Fix list for Week 4

| # | Item | Day |
|---|---|---|
| 1 | Inject anomalies (a bad deployment raising unit cost 40%, a compute spike) into a copy of the data | 16 |
| 2 | Build the Isolation Forest detector and measure precision and recall | 17 |
| 3 | Webhook alert and a pipeline runner | 18 |
| 4 | Sankey diagram and waterfall chart | 19 |
| 5 | Final tests, README, screenshots and demo script | 20 |
