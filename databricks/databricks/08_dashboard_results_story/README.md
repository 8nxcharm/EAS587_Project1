# 08_dashboard_results_story

## What was done
We created a final results notebook with charts comparing our ML models and same trip fare predictions, along with the main data.

## Why
We presented the main project findings visually all in one place for the final presentation. 

## How
We loaded the saved modeling output tables (`model_results_teslim` and `same_trip_predictions_teslim`) into pandas and plotted them using Matplotlib.

## What we tried and didn't work
- We tried plotting directly from the full 10.5Million row Gold table but that was too slow and noisy and using the saved summary and model output tables kept the charts fast and readable.

## Inputs
- `workspace.uber_effect.model_results_teslim` (from `05_modeling`)
- `workspace.uber_effect.same_trip_predictions_teslim` (from `05_modeling`)

## Outputs
- Model MAE comparison bar chart
- Same trip predicted fare comparison bar chart

## How to reproduce
Run `05_modeling/01_fare_modeling` first, then open `01_results_story`, attach Serverless compute, and click **Run all**.