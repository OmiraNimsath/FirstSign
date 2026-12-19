# NAB CloudWatch validation results

Across 17 series, the scored intervals cover 46.84 series-days.
The cutoffs were chosen on these same intervals. Final test performance is unknown.

| Method | Training | Cutoff | Caught | False alarms | Per series-day | Median / worst delay (min) | Point precision | Point recall |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed limits | Raw | 4.5 | 5/7 | 65 | 1.388 | 505 / 700 | 24.2% | 16.1% |
| Rolling z-score | Raw | 10 | 4/7 | 89 | 1.900 | 427.5 / 505 | 10.5% | 1.1% |
| Fixed limits | Clean | 6.25 | 5/7 | 53 | 1.132 | 505 / 955 | 24.5% | 16.0% |
| Rolling z-score | Clean | 10 | 4/7 | 89 | 1.900 | 427.5 / 505 | 10.5% | 1.1% |

Delays start at the beginning of each NAB label window and include only detected windows.
A dash indicates an undefined metric. Broad labels and five-minute sampling limit timing accuracy.

See the [validation method](../README.md#compare-the-baselines) for the split and cutoff rules.
