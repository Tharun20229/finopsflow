# Anomaly injection and features (Day 16)

## Why inject anomalies

The billing data has no labelled anomalies, so a detector cannot be scored on it. A copy of the data is
changed in known ways, and the changes are recorded in a label table. The detector built on Days 17 and 18
is then scored against that known answer. The original tables are never modified.

## What is injected (seed 42)

| Type | Events | What changes | Real-world story |
|---|---|---|---|
| spike | 20 | one resource-day cost x3 to x8 | a runaway instance |
| drop | 8 | one resource-day cost falls to 2 to 10 percent | an outage or a missing feed |
| deployment | 1 (350 resource-days, 40 accounts) | Compute cost +40 percent for 10 days, transactions unchanged | a bad release that raises the unit cost of serving a customer by 40 percent |

The deployment window is 7 to 16 February 2026. Total cost rises by 0.47 percent.

Rules: nothing is injected in the first 28 days, and two anomalies on the same resource are at least 14 days apart.

## Assumptions

- A "resource" is an account plus a service category (240 resources), because the billing data has no
  individual resource IDs.
- Rows with no cost on a day do not exist, so they are never treated as zero. The baseline is the previous
  days that had cost.

## Features

| Table | Grain | Baseline | Key features |
|---|---|---|---|
| `anomaly_features_resource_day` | account, service, day (57,588 rows) | previous 14 days with cost | z_score, ratio_to_baseline, day_over_day_change, unit_cost_ratio, day_of_week |
| `anomaly_features_service_day` | service, day (2,190 rows) | previous 28 days | the same, plus unit_cost_per_1k and unit_cost_z_score |

A row is scorable once it has at least 7 previous days (97 percent of resource-days).
No labels are used in the features.

## What the check showed (how well the features separate the anomalies)

| Anomaly | Where it shows | Finding |
|---|---|---|
| spike | resource level | median z-score 7.2. 75 percent have z above 3, and 90 percent have ratio above 2. Spikes of 3x can look small when the day was already high. |
| drop | resource level, **ratio** | z-score misses them (median -1.7) because cost cannot fall below zero, but the ratio to baseline is about 0.03, far below the normal range. |
| deployment | **service level, unit cost ratio** | invisible per resource (median z 0.3). For Compute overall the unit cost ratio is 1.40 on day 1 and stays between 1.22 and 1.46 on all 10 days, above the normal 99th percentile of 1.16. Its z-score fades after day 3 because the baseline absorbs the higher days. |

Normal days are noisy: a z-score above 3 occurs on 2.9 percent of normal resource-days. A detector that uses
z-score alone would raise many false alarms, so Day 17 combines several features.

## Limits

- The first days of December 2025 have no history and cannot be scored.
- Results depend on the seed. A different seed gives different anomalies.
- The anomalies are synthetic, so detection results show the method works on these cases and say nothing
  about real-world accuracy.
