-- Staging: one row per day and plan tier.
select
    activity_date,
    plan_tier,
    is_premium,
    active_users
from {{ source('finopsflow', 'daily_active_users') }}
