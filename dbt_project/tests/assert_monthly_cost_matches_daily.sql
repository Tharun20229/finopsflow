-- Fails if the monthly rollup does not add up to the daily table.
with monthly as (select sum(effective_cost) as cost from {{ ref('monthly_cost_by_service_category') }}),
     daily   as (select sum(effective_cost) as cost from {{ ref('daily_cost_by_account_service') }})
select monthly.cost as monthly_cost, daily.cost as daily_cost
from monthly, daily
where abs(monthly.cost - daily.cost) > 0.01
