-- Unit economics per day: cloud cost compared with business activity.
-- Ratios are cost divided by transactions or revenue for that day.
with cost as (
    select
        charge_date,
        sum(effective_cost)  as effective_cost,
        sum(transactions)    as transactions,
        sum(revenue_usd)     as revenue_usd
    from {{ ref('daily_cost_by_account_service') }}
    group by 1
),

users as (
    select
        activity_date,
        sum(active_users)                                      as active_users,
        sum(case when is_premium then active_users else 0 end) as premium_users
    from {{ ref('stg_daily_active_users') }}
    group by 1
)

select
    cost.charge_date,
    cost.effective_cost,
    cost.transactions,
    cost.revenue_usd,
    users.active_users,
    users.premium_users,
    cost.effective_cost / nullif(cost.transactions, 0) * 1000  as cost_per_1k_transactions,
    cost.effective_cost / nullif(cost.revenue_usd, 0)          as cost_per_revenue_dollar
from cost
left join users on users.activity_date = cost.charge_date
