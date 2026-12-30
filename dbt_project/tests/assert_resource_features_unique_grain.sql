-- Fails if a resource-day appears more than once in the feature table.
select charge_date, sub_account_id, service_category, count(*) as n
from {{ ref('anomaly_features_resource_day') }}
group by 1, 2, 3
having count(*) > 1
