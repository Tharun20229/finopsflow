-- One row per day: what one active user, and one Premium user, cost that day.
select
    charge_date,
    sum(allocated_cost)                                                     as effective_cost,
    sum(active_users)                                                       as active_users,
    sum(case when is_premium then active_users else 0 end)                  as premium_users,
    sum(case when is_premium then allocated_cost else 0 end)                as premium_cost,
    sum(allocated_cost) / sum(active_users)                                 as cost_per_user,
    sum(case when is_premium then allocated_cost else 0 end)
        / nullif(sum(case when is_premium then active_users else 0 end), 0) as cost_per_premium_user,
    (sum(case when is_premium then allocated_cost else 0 end)
        / nullif(sum(case when is_premium then active_users else 0 end), 0))
        / (sum(allocated_cost) / sum(active_users))                         as premium_cost_multiple
from {{ ref('daily_cost_per_tier') }}
group by 1
