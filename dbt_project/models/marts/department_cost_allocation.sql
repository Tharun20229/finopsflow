-- Cost allocation by department, one row per day, department, service and cost type.
--
-- Rules (proportional allocation by direct spend):
--   direct    cost of a non-shared service that carries a department tag
--   shared    cost of a shared service (see var shared_service_categories),
--             split across departments by each department's share of that
--             day's direct cost
--   unassigned cost with no department tag, split the same way
-- Every dollar is assigned exactly once, so the total equals the actual cost.
{% set shared_categories = var('shared_service_categories') %}
{% set unassigned = var('unassigned_department') %}

with classified as (
    select
        charge_date,
        department,
        service_name,
        service_category,
        effective_cost,
        case
            when service_category in (
                {%- for c in shared_categories -%}'{{ c }}'{{ ', ' if not loop.last }}{%- endfor -%}
            ) then 'shared'
            when department = '{{ unassigned }}' then 'unassigned'
            else 'direct'
        end as cost_type
    from {{ ref('stg_focus_billing') }}
),

direct as (
    select
        charge_date,
        department,
        service_name,
        service_category,
        'direct'                as cost_type,
        sum(effective_cost)     as effective_cost
    from classified
    where cost_type = 'direct'
    group by 1, 2, 3, 4
),

shares as (
    select
        charge_date,
        department,
        sum(effective_cost) / sum(sum(effective_cost)) over (partition by charge_date) as share
    from direct
    group by charge_date, department
),

pool as (
    select
        charge_date,
        service_name,
        service_category,
        case cost_type
            when 'shared' then 'allocated_shared'
            else 'allocated_unassigned'
        end                     as cost_type,
        sum(effective_cost)     as effective_cost
    from classified
    where cost_type in ('shared', 'unassigned')
    group by 1, 2, 3, 4
),

allocated as (
    select
        pool.charge_date,
        shares.department,
        pool.service_name,
        pool.service_category,
        pool.cost_type,
        pool.effective_cost * shares.share as effective_cost
    from pool
    join shares on shares.charge_date = pool.charge_date
)

select * from direct
union all
select * from allocated
