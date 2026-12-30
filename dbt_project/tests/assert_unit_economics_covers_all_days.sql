-- Fails if the unit economics table loses or adds days compared with the cost table.
with a as (select count(distinct charge_date) as n from {{ ref('daily_cost_by_account_service') }}),
     b as (select count(*) as n from {{ ref('daily_unit_economics') }})
select a.n as cost_days, b.n as unit_economics_days
from a, b
where a.n <> b.n
