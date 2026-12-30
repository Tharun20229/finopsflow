-- Monthly unit economics. Ratios are recomputed from monthly totals
-- (sum of cost / sum of transactions), never averaged from daily ratios.
select
    cast(date_trunc('month', charge_date) as date)             as billing_month,
    count(*)                                                   as days,
    sum(effective_cost)                                        as effective_cost,
    sum(transactions)                                          as transactions,
    sum(revenue_usd)                                           as revenue_usd,
    avg(active_users)                                          as avg_daily_active_users,
    avg(premium_users)                                         as avg_daily_premium_users,
    sum(effective_cost) / nullif(sum(transactions), 0) * 1000  as cost_per_1k_transactions,
    sum(effective_cost) / nullif(sum(revenue_usd), 0)          as cost_per_revenue_dollar
from {{ ref('daily_unit_economics') }}
group by 1
