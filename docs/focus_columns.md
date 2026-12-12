# FOCUS columns used in FinOpsFlow

Day 3 agreement. The project supports **18 core FOCUS columns** plus **3 custom
`x_` columns**. The raw-to-FOCUS rules are in `focus/mappings/raw_to_focus.yml`.

Source data: `data/processed/billing_clean.parquet` (99,880 rows, Dec 2025 to Nov 2026).

## Core FOCUS columns

| FOCUS column | Raw source | Rule | Notes |
|---|---|---|---|
| BillingAccountId | none | constant `BA-FINOPSFLOW` | Raw data has one payer, so one billing account |
| SubAccountId | `account_id` | copy | 40 accounts |
| BillingPeriodStart | `billing_date` | first day of month | Same style as the FOCUS sample |
| BillingPeriodEnd | `billing_date` | first day of next month | End date is exclusive |
| ChargePeriodStart | `billing_date` | copy | Daily grain |
| ChargePeriodEnd | `billing_date` | plus one day | End date is exclusive |
| BillingCurrency | none | constant `USD` | Column is `cost_usd` |
| ChargeCategory | none | constant `Usage` | All rows are usage charges |
| ChargeFrequency | none | constant `Usage-Based` | |
| BilledCost | `cost_usd` | copy | |
| EffectiveCost | `cost_usd` | copy | Assumes no discounts or amortization in the raw data |
| ConsumedQuantity | `usage_quantity` | copy | 80 negative values are kept and flagged |
| ConsumedUnit | `usage_unit` | copy | hours, GB, GB-month |
| ProviderName | none | constant `AWS` | Raw regions are AWS style |
| RegionId | `region` | copy | 5 regions |
| ServiceName | `service` | copy | 7 services |
| ServiceCategory | `service` | lookup | See the table below |
| Tags | `department` | JSON text | `{"department": "Engineering"}` |

## ServiceCategory lookup

| Raw `service` | FOCUS `ServiceCategory` |
|---|---|
| Compute | Compute |
| Storage | Storage |
| Database | Databases |
| Networking | Networking |
| Load Balancing | Networking |
| Analytics | Analytics |
| AI/ML | AI and Machine Learning |

## Custom columns (unit economics)

| Column | Raw source | Used for |
|---|---|---|
| x_Transactions | `transactions` | Cost per transaction |
| x_RevenueUsd | `revenue_usd` | Cost as a share of revenue |
| x_UsageNegative | `usage_negative` | Filtering possible credits or refunds |

## Assumptions to state in the final report

1. `ProviderName` is `AWS` for the whole raw file, because the raw data has no provider column.
2. `EffectiveCost` equals `BilledCost`, because the raw data has no discount information.
3. The Azure rows needed for the mid-project audit come from `focus_sample_10000.csv` (491 Microsoft rows), not from the raw file.
4. Columns not listed here (for example `ListCost`, `ResourceId`, commitment discounts) are not populated, because the raw data has nothing to map them from.

## Table names

| Table | Contents |
|---|---|
| `raw_billing` | Cleaned raw data, unchanged |
| `focus_billing` | Normalized FOCUS data |
| `daily_active_users` | Generated on Day 11 |
