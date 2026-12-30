-- Fails if a service-day appears more than once in the feature table.
select charge_date, service_category, count(*) as n
from {{ ref('anomaly_features_service_day') }}
group by 1, 2
having count(*) > 1
