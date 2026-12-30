-- Every single day must also balance, so no day can hide a loss with a gain on another.
with allocated as (
    select charge_date, sum(effective_cost) as cost
    from {{ ref('department_cost_allocation') }} group by 1
),
actual as (
    select charge_date, sum(effective_cost) as cost
    from {{ ref('stg_focus_billing') }} group by 1
)
select actual.charge_date, allocated.cost as allocated_cost, actual.cost as actual_cost
from actual
left join allocated using (charge_date)
where allocated.cost is null or abs(allocated.cost - actual.cost) > 0.01
