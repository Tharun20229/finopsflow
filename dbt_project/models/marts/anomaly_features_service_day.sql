-- Features for anomaly detection, one row per service category per day (all accounts together).
-- A change that hits many accounts at once, such as a bad release, is easy to see here
-- even when no single account looks unusual. The baseline is the previous
-- baseline_days_service days.
{% set n = var('baseline_days_service') %}

with base as (
    select
        charge_date,
        service_category,
        sum(effective_cost)                                         as cost,
        sum(transactions)                                           as transactions,
        count(*)                                                    as resources,
        sum(effective_cost) / nullif(sum(transactions), 0) * 1000   as unit_cost_per_1k
    from {{ source('finopsflow', 'anomaly_test_daily_cost') }}
    group by 1, 2
),

stats as (
    select
        *,
        avg(cost)               over w_prev  as baseline_mean,
        stddev_samp(cost)       over w_prev  as baseline_std,
        count(cost)             over w_prev  as baseline_n,
        avg(unit_cost_per_1k)   over w_prev  as baseline_unit_cost,
        stddev_samp(unit_cost_per_1k) over w_prev as baseline_unit_cost_std,
        lag(cost)               over w_all   as previous_cost
    from base
    window
        w_all  as (partition by service_category order by charge_date),
        w_prev as (w_all rows between {{ n }} preceding and 1 preceding)
)

select
    charge_date,
    service_category,
    cost,
    transactions,
    resources,
    baseline_n,
    baseline_mean,
    baseline_std,
    (cost - baseline_mean) / nullif(baseline_std, 0)                          as z_score,
    cost / nullif(baseline_mean, 0)                                           as ratio_to_baseline,
    cost / nullif(previous_cost, 0) - 1                                       as day_over_day_change,
    unit_cost_per_1k,
    unit_cost_per_1k / nullif(baseline_unit_cost, 0)                          as unit_cost_ratio,
    (unit_cost_per_1k - baseline_unit_cost) / nullif(baseline_unit_cost_std, 0) as unit_cost_z_score,
    dayofweek(charge_date)                                                    as day_of_week,
    baseline_n >= {{ var('min_baseline_obs') }}                               as is_scorable
from stats
