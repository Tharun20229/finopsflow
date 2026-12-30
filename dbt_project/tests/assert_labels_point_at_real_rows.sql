-- Fails if a label does not match a row in the anomaly test data.
select l.event_id, l.charge_date, l.sub_account_id, l.service_category
from {{ source('finopsflow', 'anomaly_labels') }} l
left join {{ source('finopsflow', 'anomaly_test_daily_cost') }} d
  on d.charge_date = l.charge_date
 and d.sub_account_id = l.sub_account_id
 and d.service_category = l.service_category
where d.charge_date is null
