-- Fails if a day and plan tier appear more than once in the DAU data.
select activity_date, plan_tier, count(*) as n
from {{ ref('stg_daily_active_users') }}
group by 1, 2
having count(*) > 1
