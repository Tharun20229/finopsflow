-- Fails if the per-user tables lose or add days compared with the cost table.
with a as (select count(*) as n from {{ ref('daily_unit_economics') }}),
     b as (select count(*) as n from {{ ref('daily_user_unit_cost') }})
select a.n as cost_days, b.n as user_cost_days
from a, b
where a.n <> b.n
