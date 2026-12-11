# Databricks notebook source
# MAGIC %md
# MAGIC # The Uber Effect: Final Results
# MAGIC
# MAGIC **Key Data Notes:**
# MAGIC - All fare comparisons use **median** fare per mile (2025 Yellow Taxi outliers inflate the mean).
# MAGIC - Market share uses **raw trip counts** because August 2019 Uber data had missing ($0) fares.

# COMMAND ----------

import matplotlib.pyplot as plt

model_df = spark.table("workspace.uber_effect.model_results_teslim").toPandas()
same_trip = spark.table("workspace.uber_effect.same_trip_predictions_teslim").toPandas()


plt.figure(figsize=(8, 4))
plt.barh(model_df['model'], model_df['MAE'])
plt.xlabel("MAE ($)")
plt.title("Model MAE Comparison")
plt.tight_layout()
plt.show()


pivot = same_trip.pivot(index='trip_type', columns='carrier', values='predicted_fare')
pivot.plot(kind='bar', figsize=(8, 4))
plt.ylabel("Predicted Fare ($)")
plt.xlabel("")
plt.title("Predicted Fare for Identical 2025 Trips: Taxi vs. Uber vs. Lyft")
plt.xticks(rotation=0)
plt.tight_layout()
plt.show()

# COMMAND ----------

