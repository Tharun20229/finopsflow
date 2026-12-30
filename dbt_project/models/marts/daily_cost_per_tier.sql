-- Each day's total cost split across plan tiers (Free, Pro, Premium).
--
-- A tier's share of the day's cost = its weighted users / all weighted users,
-- where weighted users = active users x the tier weight (var tier_cost_weights).
-- With equal weights this is a plain even split per user.
{% set weights = var('tier_cost_weights') %}

with day_cost as (
    select charge_date, effective_cost
    from {{ ref('daily_unit_economics') }}
),

tiers as (
    select
        activity_date,
        plan_tier,
        is_premium,
        active_users,
        case
            {%- for tier, weight in weights.items() %}
            when plan_tier = '{{ tier }}' then {{ weight }}
            {%- endfor %}
        end as weight
    from {{ ref('stg_daily_active_users') }}
),

weighted as (
    select
        *,
        active_users * weight                                          as weighted_users,
        sum(active_users * weight) over (partition by activity_date)   as day_weighted_users
    from tiers
)

select
    day_cost.charge_date,
    weighted.plan_tier,
    weighted.is_premium,
    weighted.active_users,
    weighted.weight,
    day_cost.effective_cost * weighted.weighted_users / weighted.day_weighted_users
        as allocated_cost,
    day_cost.effective_cost * weighted.weighted_users / weighted.day_weighted_users
        / weighted.active_users
        as cost_per_user
from weighted
join day_cost on day_cost.charge_date = weighted.activity_date
