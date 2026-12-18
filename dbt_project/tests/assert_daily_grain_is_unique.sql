-- Fails if a day/account/service category combination appears more than once.
select charge_date, sub_account_id, service_category, count(*) as n
from {{ ref('daily_cost_by_account_service') }}
group by 1, 2, 3
having count(*) > 1
