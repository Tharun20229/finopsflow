-- Aggregate: monthly rollup built from the daily table.
select
    cast(date_trunc('month', charge_date) as date)  as billing_month,
    service_category,
    sum(line_items)      as line_items,
    sum(billed_cost)     as billed_cost,
    sum(effective_cost)  as effective_cost,
    sum(transactions)    as transactions,
    sum(revenue_usd)     as revenue_usd
from {{ ref('daily_cost_by_account_service') }}
group by 1, 2
