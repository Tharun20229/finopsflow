-- Fails if any line item has a negative cost (this dataset has no credits).
select *
from {{ ref('stg_focus_billing') }}
where billed_cost < 0 or effective_cost < 0
