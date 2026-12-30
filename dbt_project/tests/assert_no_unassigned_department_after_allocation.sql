-- After allocation no cost may remain on the Unassigned department.
select *
from {{ ref('department_cost_allocation') }}
where department = '{{ var("unassigned_department") }}'
