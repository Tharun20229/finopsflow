-- Monthly cost per user per day. Ratios are total cost divided by total user-days
-- (the sum of daily active users), never an average of daily ratios.
select
    cast(date_trunc('month', charge_date) as date)      as billing_month,
    count(*)                                            as days,
    sum(effective_cost)                                 as effective_cost,
    sum(premium_cost)                                   as premium_cost,
    avg(active_users)                                   as avg_daily_active_users,
    avg(premium_users)                                  as avg_daily_premium_users,
    sum(effective_cost) / sum(active_users)             as cost_per_user,
    sum(premium_cost) / nullif(sum(premium_users), 0)   as cost_per_premium_user,
    (sum(premium_cost) / nullif(sum(premium_users), 0))
        / (sum(effective_cost) / sum(active_users))     as premium_cost_multiple
from {{ ref('daily_user_unit_cost') }}
group by 1
