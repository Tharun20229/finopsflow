-- Fails if the service-day table does not add up to the anomaly test data.
with src as (select sum(effective_cost) as cost from {{ source('finopsflow', 'anomaly_test_daily_cost') }}),
     feat as (select sum(cost) as cost from {{ ref('anomaly_features_service_day') }})
select src.cost as source_cost, feat.cost as feature_cost
from src, feat
where abs(src.cost - feat.cost) > 0.01
