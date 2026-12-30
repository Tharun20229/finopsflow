-- Each month, the department shares of cost must add up to 100 percent.
select billing_month, sum(share_of_month_cost) as total_share
from {{ ref('monthly_department_cost') }}
group by 1
having abs(sum(share_of_month_cost) - 1) > 1e-9
