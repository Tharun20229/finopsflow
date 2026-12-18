-- Aggregate: cost per day, per account, per service category.
select
    charge_date,
    sub_account_id,
    service_category,
    count(*)             as line_items,
    sum(billed_cost)     as billed_cost,
    sum(effective_cost)  as effective_cost,
    sum(transactions)    as transactions,
    sum(revenue_usd)     as revenue_usd
from {{ ref('stg_focus_billing') }}
group by 1, 2, 3
