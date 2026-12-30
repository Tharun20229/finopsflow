-- Fails if a monthly cost per 1k transactions is not total cost / total transactions.
with recomputed as (
    select
        cast(date_trunc('month', charge_date) as date)  as billing_month,
        sum(effective_cost) / sum(transactions) * 1000  as expected
    from {{ ref('daily_unit_economics') }}
    group by 1
)
select m.billing_month, m.cost_per_1k_transactions, r.expected
from {{ ref('monthly_unit_economics') }} m
join recomputed r using (billing_month)
where abs(m.cost_per_1k_transactions - r.expected) > 1e-9
