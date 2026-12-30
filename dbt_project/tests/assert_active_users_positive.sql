-- Fails if any tier has zero or negative users on a day.
select *
from {{ ref('stg_daily_active_users') }}
where active_users <= 0
