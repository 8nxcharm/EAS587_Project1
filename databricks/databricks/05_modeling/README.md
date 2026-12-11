# 05_modeling

## What was done
We built and compared 5 regression models to predict trip `fare` using a 5% sample, then used the model to compare predicted fares for the exact same trip across Yellow Taxi, Uber, and Lyft.

## Why
We tested whether Uber and Lyft were actually cheaper than taxis for the same ride (same distance, duration, time, and airport status) and see if adding weather and zone types improves fare prediction.

## How
- Took a 5% random sample (`seed=42`, 525,080 rows) from `workspace.uber_effect.gold_ml_features_enriched` in Spark before converting to pandas.
- Used an 80/20 train/test split (`random_state=42`) and encoding (`pd.get_dummies`).
- Evaluated models using MAE (primary metric, since 2025 Yellow Taxi outliers skew the mean), RMSE, and R2.
- Tested base features, then added the weather and zone type columns (`pu_zone_type`, `do_zone_type`) and ran a tuned version.

## Results
- Linear Regression (Base): MAE $3.65, RMSE $7.10, R2 0.8071
- Log-Ridge (Base): MAE $5.53, RMSE $20.01, R2 -0.5325
- HistGradientBoosting (Base): MAE $2.93, RMSE $6.47, R2 0.8396
- HistGradientBoosting (Enriched): MAE $2.82, RMSE $6.21, R2 0.8522
- HistGradientBoosting (Enriched + Tuned): MAE $2.81, RMSE $6.22, R2 0.8520

Same-trip predictions (2025):
- City (3 mi, 15 min): Yellow $17.27, Lyft $18.06, Uber $18.59
- Airport (18 mi, 45 min): Yellow $72.79, Lyft $78.38, Uber $86.30

## What was tried and didn't work
- Log Ridge Regression didnt work (R2 -0.5325, RMSE $20.01) because converting log predictions back with `expm1` magnified errors on long trips and fare outliers.
- Plain Linear Regression struggled with non linear pricing like the $70 airport flat rate and surge pricing.
- Tuning (`max_iter=250, max_depth=12, learning_rate=0.05`) only changed MAE by $0.01 ($2.82 to $2.81), showing bad returns compared to adding other features.

## Inputs
- `workspace.uber_effect.gold_ml_features_enriched` (depends on folders 03, 04, and 06)

## Outputs
- `workspace.uber_effect.model_results_teslim`
- `workspace.uber_effect.same_trip_predictions_teslim`

## How to reproduce
Open `01_fare_modeling`, attach Serverless compute, and click **Run all**. Do not re run notebooks in folders 01-04 or 06.