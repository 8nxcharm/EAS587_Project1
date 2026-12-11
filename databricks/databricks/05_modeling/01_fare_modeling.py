# Databricks notebook source
import pandas as pd
import numpy as np

df_spark = spark.table("workspace.uber_effect.gold_ml_features_enriched")
df = df_spark.sample(False, 0.05, seed=42).toPandas()

print(df.shape)
print(df.columns.tolist())
print(df['carrier'].unique())
print(df['service'].unique())

# COMMAND ----------

from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score


print(df.groupby(['year', 'service'])['fare_per_mile'].agg(['median', 'mean']).round(2))

base_cols = ['distance', 'duration_min', 'hour', 'month_num', 'day_of_week', 'year',
             'carrier', 'service', 'airport_trip', 'is_weekend']

extra_cols = ['pu_zone_type', 'do_zone_type', 'temp_max_c', 'temp_min_c',
              'precip_mm', 'snow_cm', 'rain_day']

data = df[base_cols + extra_cols + ['fare']].dropna()

y = data['fare']
X_base = pd.get_dummies(data[base_cols], drop_first=True)
X_enriched = pd.get_dummies(data[base_cols + extra_cols], drop_first=True)

Xb_train, Xb_test, y_train, y_test = train_test_split(X_base, y, test_size=0.2, random_state=42)
Xe_train, Xe_test, _, _ = train_test_split(X_enriched, y, test_size=0.2, random_state=42)

print("Train rows:", len(Xb_train), "Test rows:", len(Xb_test))

# COMMAND ----------

from sklearn.linear_model import LinearRegression, Ridge
from sklearn.ensemble import HistGradientBoostingRegressor

results = []


lr = LinearRegression()
lr.fit(Xb_train, y_train)
pred = lr.predict(Xb_test)
results.append(['Linear Regression (Base)', round(mean_absolute_error(y_test, pred), 2),
                round(root_mean_squared_error(y_test, pred), 2), round(r2_score(y_test, pred), 4)])


ridge = Ridge(alpha=1.0)
ridge.fit(Xb_train, np.log1p(y_train))
pred = np.expm1(ridge.predict(Xb_test))
results.append(['Log-Ridge (Base)', round(mean_absolute_error(y_test, pred), 2),
                round(root_mean_squared_error(y_test, pred), 2), round(r2_score(y_test, pred), 4)])


hgb = HistGradientBoostingRegressor(max_iter=150, max_depth=8, random_state=42)
hgb.fit(Xb_train, y_train)
pred = hgb.predict(Xb_test)
results.append(['HistGradientBoosting (Base)', round(mean_absolute_error(y_test, pred), 2),
                round(root_mean_squared_error(y_test, pred), 2), round(r2_score(y_test, pred), 4)])

print(pd.DataFrame(results, columns=['model', 'MAE', 'RMSE', 'R2']))

# COMMAND ----------


hgb_en = HistGradientBoostingRegressor(max_iter=150, max_depth=8, random_state=42)
hgb_en.fit(Xe_train, y_train)
pred = hgb_en.predict(Xe_test)
results.append(['HistGradientBoosting (Enriched)', round(mean_absolute_error(y_test, pred), 2),
                round(root_mean_squared_error(y_test, pred), 2), round(r2_score(y_test, pred), 4)])


hgb_tuned = HistGradientBoostingRegressor(max_iter=250, max_depth=12, learning_rate=0.05, random_state=42)
hgb_tuned.fit(Xe_train, y_train)
pred = hgb_tuned.predict(Xe_test)
results.append(['HistGradientBoosting (Enriched + Tuned)', round(mean_absolute_error(y_test, pred), 2),
                round(root_mean_squared_error(y_test, pred), 2), round(r2_score(y_test, pred), 4)])

results_df = pd.DataFrame(results, columns=['model', 'MAE', 'RMSE', 'R2'])
display(results_df)

spark.createDataFrame(results_df).write.mode("overwrite").saveAsTable("workspace.uber_effect.model_results_teslim")

# COMMAND ----------

trips = pd.DataFrame([
    {'trip_type': 'City (3 mi, 15 min)', 'distance': 3.0, 'duration_min': 15.0, 'hour': 17, 'month_num': 7, 'day_of_week': 3, 'year': 2025, 'airport_trip': False, 'is_weekend': False, 'carrier': 'Yellow', 'service': 'yellow'},
    {'trip_type': 'City (3 mi, 15 min)', 'distance': 3.0, 'duration_min': 15.0, 'hour': 17, 'month_num': 7, 'day_of_week': 3, 'year': 2025, 'airport_trip': False, 'is_weekend': False, 'carrier': 'Uber',   'service': 'fhvhv'},
    {'trip_type': 'City (3 mi, 15 min)', 'distance': 3.0, 'duration_min': 15.0, 'hour': 17, 'month_num': 7, 'day_of_week': 3, 'year': 2025, 'airport_trip': False, 'is_weekend': False, 'carrier': 'Lyft',   'service': 'fhvhv'},
    {'trip_type': 'Airport (18 mi, 45 min)', 'distance': 18.0, 'duration_min': 45.0, 'hour': 14, 'month_num': 7, 'day_of_week': 3, 'year': 2025, 'airport_trip': True,  'is_weekend': False, 'carrier': 'Yellow', 'service': 'yellow'},
    {'trip_type': 'Airport (18 mi, 45 min)', 'distance': 18.0, 'duration_min': 45.0, 'hour': 14, 'month_num': 7, 'day_of_week': 3, 'year': 2025, 'airport_trip': True,  'is_weekend': False, 'carrier': 'Uber',   'service': 'fhvhv'},
    {'trip_type': 'Airport (18 mi, 45 min)', 'distance': 18.0, 'duration_min': 45.0, 'hour': 14, 'month_num': 7, 'day_of_week': 3, 'year': 2025, 'airport_trip': True,  'is_weekend': False, 'carrier': 'Lyft',   'service': 'fhvhv'},
])

X_trips = pd.get_dummies(trips[base_cols]).reindex(columns=X_base.columns, fill_value=0)
trips['predicted_fare'] = hgb.predict(X_trips).round(2)

out_trips = trips[['trip_type', 'carrier', 'predicted_fare']]
display(out_trips)

spark.createDataFrame(out_trips).write.mode("overwrite").saveAsTable("workspace.uber_effect.same_trip_predictions_teslim")

# COMMAND ----------

