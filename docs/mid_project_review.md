# Mid-project review: FinOpsFlow (Week 2)

## What the review must show

| Requirement | Evidence | How to show it |
|---|---|---|
| An AWS EC2 cost and an Azure VM cost map to the identical FOCUS schema | `docs/normalization_audit.txt` | `python focus/audit_normalization.py` |
| Monthly `SUM(EffectiveCost)` over 10M rows in under 1 second | `docs/performance_report.txt` | `python db/benchmarks/run_benchmarks.py` |
| Data transformation: dbt models by Day, Account and ServiceCategory | `docs/dbt_build_results.txt` and the dbt lineage page | `dbt build`, then `dbt docs generate` and `dbt docs serve` |
| Normalized data conforms to FOCUS | `docs/validation_report.txt` | `python focus/validate.py` |

## Live demo order (about 10 minutes)

1. **Data:** raw file (100,100 rows) to cleaned (99,880) to 10M-row scaled dataset. Show `docs/data_notes.md`.
2. **Normalization audit:** run the audit script. Point at the three columns side by side (AWS EC2, Azure VM, FinOpsFlow).
3. **Validation:** run `python focus/validate.py` (28 checks) and `pytest` (32 tests).
4. **Performance:** run the benchmark script. Say both numbers: the cold run (first query, reads from disk) and the warm median.
5. **dbt:** show `dbt build` passing, then the lineage graph (`stg_focus_billing` to the daily table to the monthly table).
6. **Dashboard preview:** `SELECT * FROM monthly_cost_by_service_category`.

## Things to say honestly

- The raw data has no cloud provider, so `ProviderName` is set to `AWS`. The Azure rows in the audit come from the FOCUS sample (491 Microsoft rows).
- `EffectiveCost` equals `BilledCost` for FinOpsFlow rows because the raw data has no discount fields. In the real sample they differ for both the EC2 row and the VM row (discounts, prepaid commitments).
- The 10M-row dataset is synthetic: it is made by seeded resampling of the 99,880 cleaned rows.
- The validator checks the 18 core columns, not full FOCUS 1.0 conformance.
- Timestamps carry no time zone. The spec asks for UTC, so they are treated as UTC.
- In the sample, AWS `BillingAccountId` is stored as `1.23457E+12` (spreadsheet scientific notation), which loses digits. It is a flaw in the sample file, not in FinOpsFlow.

## Fix list for Weeks 3 and 4

| # | Item | Day |
|---|---|---|
| 1 | Generate the Daily Active Users table and the cost per transaction model | 11 |
| 2 | Allocate shared costs (Database, Networking, Load Balancing) across departments, with a test that allocated total equals actual total | 12 |
| 3 | `cost_per_user` and `cost_per_premium_user` models | 13 |
| 4 | Dashboard scaffold and KPI cards | 14 |
| 5 | Filters and the Cost per Premium User chart | 15 |
| 6 | Inject anomalies and build detector features | 16 |
