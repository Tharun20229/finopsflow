-- Fails if a monthly cost per user is not total cost / total user-days.
with expected as (
    select
        cast(date_trunc('month', charge_date) as date)   as billing_month,
        sum(effective_cost) / sum(active_users)          as cost_per_user,
        sum(premium_cost) / sum(premium_users)           as cost_per_premium_user
    from {{ ref('daily_user_unit_cost') }}
    group by 1
)
select m.billing_month
from {{ ref('monthly_user_unit_cost') }} m
join expected e using (billing_month)
where abs(m.cost_per_user - e.cost_per_user) > 1e-9
   or abs(m.cost_per_premium_user - e.cost_per_premium_user) > 1e-9
