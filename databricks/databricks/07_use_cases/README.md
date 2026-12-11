# 07_use_cases

## What was done
We combined the Gold summary tables with the same trip fare predictions from `05_modeling` to answer our main research use cases.

## Why
We used the pipeline outputs and ML to show clear answers about market share shifts ("The Uber Effect") and whether ride share apps are actually cheaper than traditional taxis.

## How
Loaded `gold_market_share`, `gold_fare_summary`, `gold_airport_summary`, and `same_trip_predictions_teslim` into pandas and compared them side by side.

## Use Cases Covered
### Use Case 1: Market Share and Pricing
- **Question:** How much market share did Uber and Lyft take from taxis, and how do their median fares and airport trips compare?
- **Why it matters:** Shows whether traditional taxis are losing volume across all trip types or holding specific categories like airport flat rates.
- **Data used:** `gold_market_share`, `gold_fare_summary`, `gold_airport_summary`.
- **Evidence & takeaway:** Using the raw counts, Uber grew from 51% of trips in 2019 to 64% in 2024. Pricing comparisons must use median fare per mile rather than mean because 2025 Yellow Taxi outliers skew the mean.

### Use Case 2: Same Trip Fare Competitiveness
- **Question:** Are Uber and Lyft actually cheaper than Yellow Taxis for the exact same trip?
- **Why it matters:** Tests whether Uber's dominance is driven by lower prices or by convenience and availability.
- **Data & model used:** `gold_ml_features_enriched` and the `HistGradientBoosting` model from `05_modeling` (`same_trip_predictions_teslim`).
- **Evidence & takeaways:** Holding distance, duration, time, and airport status constant in 2025, Yellow Taxis are predicted to be cheaper than both Lyft and Uber for a standard city trip ($17.27 vs. $18.06 and $18.59) and an airport trip ($72.79 vs. $78.38 and $86.30).

## What we tried and didn't work
- Using mean fare per mile didnt work because extreme 2025 Yellow Taxi outliers distort the average.
- Using cleaned fare rows for market share was rejected because August 2019 Uber data had missing ($0) fares so raw counts were used instead.

## Inputs
- `workspace.uber_effect.gold_market_share`
- `workspace.uber_effect.gold_fare_summary`
- `workspace.uber_effect.gold_airport_summary`
- `workspace.uber_effect.same_trip_predictions_teslim` (depends on `05_modeling`)

## Outputs
- Summary tables in `01_use_cases` supporting both use cases.

## How to reproduce
Run `05_modeling/01_fare_modeling` first, then open `01_use_cases`, and click **Run all**., attach Serverless compute, and click **Run all**.