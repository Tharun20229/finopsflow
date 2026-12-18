-- Fails if the daily table loses or adds cost compared with staging.
with mart as (select sum(effective_cost) as cost from {{ ref('daily_cost_by_account_service') }}),
     stg  as (select sum(effective_cost) as cost from {{ ref('stg_focus_billing') }})
select mart.cost as mart_cost, stg.cost as staging_cost
from mart, stg
where abs(mart.cost - stg.cost) > 0.01
