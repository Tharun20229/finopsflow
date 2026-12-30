-- Fails if any cost per user is zero or negative.
select *
from {{ ref('daily_user_unit_cost') }}
where cost_per_user <= 0 or cost_per_premium_user <= 0
