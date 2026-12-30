-- The monthly department table must add up to the allocation table.
with m as (select sum(total_cost) as cost from {{ ref('monthly_department_cost') }}),
     a as (select sum(effective_cost) as cost from {{ ref('department_cost_allocation') }})
select m.cost as monthly_cost, a.cost as allocation_cost
from m, a
where abs(m.cost - a.cost) > 0.01
