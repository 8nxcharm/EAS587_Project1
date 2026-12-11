# Databricks notebook source
import pandas as pd

market = spark.table("workspace.uber_effect.gold_market_share").toPandas()
fares = spark.table("workspace.uber_effect.gold_fare_summary").toPandas()
airport = spark.table("workspace.uber_effect.gold_airport_summary").toPandas()
same_trip = spark.table("workspace.uber_effect.same_trip_predictions_teslim").toPandas()

print("Use Case 1: Market Share (raw counts)")
display(market)

print("Use Case 1: Fare Summary (use median, not mean)")
display(fares)

print("Use Case 1: Airport Summary")
display(airport)

print("Use Case 2: Same-Trip Predicted Fares")
display(same_trip)

summary = fares[fares['carrier'].isin(['Yellow', 'Uber', 'Lyft'])]
print(summary.groupby(['carrier', 'year'])['median_fare_per_mile'].mean().round(2).unstack())

# COMMAND ----------

