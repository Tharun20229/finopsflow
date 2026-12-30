-- The key allocation test: allocated cost must add up to the actual cost.
with allocated as (select sum(effective_cost) as cost from {{ ref('department_cost_allocation') }}),
     actual    as (select sum(effective_cost) as cost from {{ ref('stg_focus_billing') }})
select allocated.cost as allocated_cost, actual.cost as actual_cost
from allocated, actual
where abs(allocated.cost - actual.cost) > 0.01
