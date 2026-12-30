-- Features for anomaly detection, one row per resource-day (account + service category).
-- Each day is compared with that resource's previous days that had cost
-- (var baseline_obs_resource). Days with no cost are not rows, so they never count as zeros.
-- No labels are used here: the features only describe the data.
{% set n = var('baseline_obs_resource') %}

with base as (
    select
        charge_date,
        sub_account_id,
        service_category,
        effective_cost                                          as cost,
        transactions,
        effective_cost / nullif(transactions, 0) * 1000         as unit_cost_per_1k
    from {{ source('finopsflow', 'anomaly_test_daily_cost') }}
),

stats as (
    select
        *,
        avg(cost)             over w_prev  as baseline_mean,
        stddev_samp(cost)     over w_prev  as baseline_std,
        count(cost)           over w_prev  as baseline_n,
        avg(unit_cost_per_1k) over w_prev  as baseline_unit_cost,
        lag(cost)             over w_all   as previous_cost
    from base
    window
        w_all  as (partition by sub_account_id, service_category order by charge_date),
        w_prev as (w_all rows between {{ n }} preceding and 1 preceding)
)

select
    charge_date,
    sub_account_id,
    service_category,
    cost,
    transactions,
    baseline_n,
    baseline_mean,
    baseline_std,
    (cost - baseline_mean) / nullif(baseline_std, 0)    as z_score,
    cost / nullif(baseline_mean, 0)                     as ratio_to_baseline,
    cost / nullif(previous_cost, 0) - 1                 as day_over_day_change,
    unit_cost_per_1k / nullif(baseline_unit_cost, 0)    as unit_cost_ratio,
    dayofweek(charge_date)                              as day_of_week,
    baseline_n >= {{ var('min_baseline_obs') }}         as is_scorable
from stats
