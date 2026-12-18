-- Staging: one row per billing line item, with clean snake_case names and the
-- department pulled out of the Tags JSON. No business logic here.
select
    cast(ChargePeriodStart as date)                 as charge_date,
    cast(BillingPeriodStart as date)                as billing_month,
    BillingAccountId                                as billing_account_id,
    SubAccountId                                    as sub_account_id,
    ProviderName                                    as provider_name,
    RegionId                                        as region_id,
    ServiceName                                     as service_name,
    ServiceCategory                                 as service_category,
    ChargeCategory                                  as charge_category,
    json_extract_string(Tags, '$.department')       as department,
    ConsumedQuantity                                as consumed_quantity,
    ConsumedUnit                                    as consumed_unit,
    BilledCost                                      as billed_cost,
    EffectiveCost                                   as effective_cost,
    x_Transactions                                  as transactions,
    x_RevenueUsd                                    as revenue_usd,
    x_UsageNegative                                 as usage_negative
from {{ source('finopsflow', 'focus_billing') }}
