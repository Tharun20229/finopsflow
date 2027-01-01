# Anomaly detector (Day 17)

## What it does

`anomaly/detect.py` reads the two dbt feature tables and flags unusual days with an Isolation Forest
(scikit-learn). It needs no labels. Alerts are written to the table `anomaly_alerts`.

| Level | Unit scored | Features | Share flagged | Finds |
|---|---|---|---|---|
| resource | account and service, one day (55,908 rows) | log of cost ratio, log of unit cost ratio | 0.2 percent | one-day spikes and drops |
| service | service category, one day (2,148 rows) | log of unit cost ratio | 1 percent | changes that hit many accounts, such as the deployment |

Features are ratios to the resource's own recent baseline (previous 14 days with cost, or 28 days at service
level). The log makes a 4x rise and a 4x fall equally far from normal.

## How the settings were chosen

- Feature sets and alert rates were compared on **seeds 1 to 8** (eight different sets of injected anomalies).
- Results are reported on **seed 42**, and on four **fresh seeds (100 to 103)** that nothing was tuned on.
- One caveat: I first saw the instability described below while looking at seed 42, so seed 42 was not
  completely untouched. The fresh seeds are the clean test. The settings were re-tuned on seeds 1 to 8 afterwards.

## A problem found and fixed: too few rows per tree

scikit-learn's default is 256 rows per tree. With 55,000 rows and a heavy tail, the top of the ranking changed
from run to run (spikes and drops found ranged from 8 to 21 of 28 across forest random seeds on the same data).
With 4,096 rows per tree the result is stable (23 to 24 of 28) and better at the same alert rate
(87 percent against 72 percent of injected spikes and drops found on seeds 1 to 8 at 0.3 percent flagged).

## Results

Seed 42, read from the dbt tables (`python anomaly/evaluate.py`):

| | Result |
|---|---|
| Events found | 25 of 29 (86 percent) |
| Spikes and drops found (resource level) | 24 of 28: spikes 16 of 20, drops 8 of 8 |
| Deployment (service level) | detected on its first day, 7 of 10 days flagged |
| Alerts | 133 (112 resource, 21 service). 31 point at an injected anomaly (precision 23 percent) |
| Stability over 10 forest seeds | spikes and drops found 23 to 24, deployment days flagged 7 |

Fresh seeds (events found of 29, precision): seed 100 20 (20 percent), seed 101 22 (23), seed 102 27 (25),
seed 103 25 (24). The deployment was caught on its first day on every seed.

Compared with a simple rule on seed 42: `|z-score| > 3` raised 1,652 resource alerts and found 15 of 28 spikes and
drops (2 percent precision). The Isolation Forest raised 112 alerts and found 24.

## How to read the precision

- Precision is measured against injected anomalies only. Some alerts fall on days the injection never touched but
  where the data itself swings far from its recent baseline (for example Databases on 3 November, cost per 1K
  transactions 1.6 times its 28-day baseline, at an ordinary cost of about $700 a day). They count as false alerts
  here, though a person might reasonably want to look at them, so true precision is somewhat higher than reported.
- Even so, most alerts are not injected anomalies, because ordinary days are noisy (a resource's daily cost moves
  about 60 percent). The alert rate is a trade-off: at 0.1 percent the detector finds 20 of 28 with 36 percent
  precision, at 0.5 percent it finds 26 of 28 with 10 percent precision.
- Catching 7 of the 10 deployment days, and all of them at a 2 percent rate, is a usable result for alerting,
  because the first day is what triggers the alert.

## Limits

- The injected anomalies raise cost without raising transactions. Features that compare cost with business volume
  therefore separate them well. A real surge in traffic raises both and would not stand out in the unit cost
  ratio; the cost ratio feature is kept for that reason.
- At service level a single feature is used, because adding more made results worse on the tuning seeds. With
  one feature the forest behaves much like ranking days by how extreme the unit cost ratio is.
- The first days of December 2025 have no history and cannot be scored.
- All data and anomalies are synthetic. These results show the method works on these cases, not how it would
  perform on real billing data.
