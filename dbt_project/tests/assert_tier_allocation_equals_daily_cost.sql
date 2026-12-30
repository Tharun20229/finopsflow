-- Each day, the cost split across tiers must add up to that day's total cost.
with split as (
    select charge_date, sum(allocated_cost) as cost
    from {{ ref('daily_cost_per_tier') }} group by 1
)
select u.charge_date, split.cost as split_cost, u.effective_cost as day_cost
from {{ ref('daily_unit_economics') }} u
left join split using (charge_date)
where split.cost is null or abs(split.cost - u.effective_cost) > 0.01
