# Data notes: profiling output

```

=== RAW: finopsflow_cloud_billing_large_raw.csv ===
Rows: 100,100   Columns: 10
Date range: 2025-12-01 to 2026-11-30 (365 days, 0 unparseable)
Exact duplicate rows: 100
Negative usage_quantity rows: 81

Missing values:
department    251
cost_usd      120

Total cost_usd: $2,551,477.53
Total revenue_usd: $4,453,684.70

Monthly cost and unit cost:
              cost  transactions  cost_per_1k_tx
month                                           
2025-12  245534.36     126505175            1.94
2026-01  204506.07     126355116            1.62
2026-02  185213.04     111691501            1.66
2026-03  199616.27     123163230            1.62
2026-04  202863.39     121706841            1.67
2026-05  212906.81     124981979            1.70
2026-06  204320.64     122975516            1.66
2026-07  218614.28     125664114            1.74
2026-08  219183.73     124579794            1.76
2026-09  207813.96     121686383            1.71
2026-10  226836.81     126712013            1.79
2026-11  224068.17     122020801            1.84

service: 7 values
service
Compute           27388
Storage           17914
Database          15835
Networking        12972
Analytics         12000
AI/ML              8908
Load Balancing     5083

region: 5 values
region
ap-south-1        37899
us-east-1         19986
ap-southeast-1    16959
eu-west-1         13317
us-west-2         11939

department: 6 values
department
Engineering    29915
Operations     18021
Analytics      17998
Product        12105
Marketing      11847
Finance         9963

usage_unit: 3 values
usage_unit
hours       69214
GB-month    17914
GB          12972

=== FOCUS: focus_sample_10000.csv ===
Rows: 10,000   Columns: 44
Charge period: 2024-09-01 00:00:00 to 2024-09-30 23:00:00
Providers: {'AWS': 9441, 'Microsoft': 491, 'Oracle': 68}
Fully empty columns: ['ChargeClass']
BilledCost: sum=151.43, non-zero rows=6811
EffectiveCost: sum=101.36, non-zero rows=588
ListCost: sum=158.71, non-zero rows=6804

Columns:
AvailabilityZone, BilledCost, BillingAccountId, BillingAccountName, BillingCurrency, BillingPeriodEnd, BillingPeriodStart, ChargeCategory, ChargeClass, ChargeDescription, ChargeFrequency, ChargePeriodEnd, ChargePeriodStart, CommitmentDiscountCategory, CommitmentDiscountId, CommitmentDiscountName, CommitmentDiscountStatus, CommitmentDiscountType, ConsumedQuantity, ConsumedUnit, ContractedCost, ContractedUnitPrice, EffectiveCost, InvoiceIssuerName, ListCost, ListUnitPrice, PricingCategory, PricingQuantity, PricingUnit, ProviderName, PublisherName, RegionId, RegionName, ResourceId, ResourceName, ResourceType, ServiceCategory, Id, ServiceName, SkuId, SkuPriceId, SubAccountId, SubAccountName, Tags
```
