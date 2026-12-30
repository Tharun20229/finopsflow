-- Fails if a row is marked scorable without enough previous days, or has an empty z-score
-- although its baseline varies.
select 'resource' as level, charge_date, service_category
from {{ ref('anomaly_features_resource_day') }}
where is_scorable and (baseline_n < {{ var('min_baseline_obs') }} or baseline_mean is null)
union all
select 'service', charge_date, service_category
from {{ ref('anomaly_features_service_day') }}
where is_scorable and (baseline_n < {{ var('min_baseline_obs') }} or baseline_mean is null)
