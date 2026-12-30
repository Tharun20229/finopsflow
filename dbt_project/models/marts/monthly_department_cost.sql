-- Monthly cost per department after allocation, split by where the cost came from.
with monthly as (
    select
        cast(date_trunc('month', charge_date) as date)                                      as billing_month,
        department,
        sum(case when cost_type = 'direct'               then effective_cost else 0 end)    as direct_cost,
        sum(case when cost_type = 'allocated_shared'     then effective_cost else 0 end)    as allocated_shared_cost,
        sum(case when cost_type = 'allocated_unassigned' then effective_cost else 0 end)    as allocated_unassigned_cost,
        sum(effective_cost)                                                                 as total_cost
    from {{ ref('department_cost_allocation') }}
    group by 1, 2
)

select
    *,
    total_cost / sum(total_cost) over (partition by billing_month) as share_of_month_cost
from monthly
