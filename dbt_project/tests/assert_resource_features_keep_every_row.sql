-- Fails if the feature table loses or adds rows compared with the anomaly test data.
with src as (select count(*) as n from {{ source('finopsflow', 'anomaly_test_daily_cost') }}),
     feat as (select count(*) as n from {{ ref('anomaly_features_resource_day') }})
select src.n as source_rows, feat.n as feature_rows
from src, feat
where src.n <> feat.n
