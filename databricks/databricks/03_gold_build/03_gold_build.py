# Databricks notebook source
spark.sql("USE CATALOG workspace")
spark.sql("USE SCHEMA uber_effect")

# COMMAND ----------

df_gold = spark.sql("""
    WITH raw AS (
        SELECT 'yellow' AS service, 'Yellow' AS carrier,
               substring(source_file, length(source_file) - 14, 7) AS month
        FROM bronze_yellow
        UNION ALL
        SELECT 'green', 'Green', substring(source_file, length(source_file) - 14, 7)
        FROM bronze_green
        UNION ALL
        SELECT 'fhvhv',
               CASE upper(trim(hvfhs_license_num)) WHEN 'HV0003' THEN 'Uber'
                                                   WHEN 'HV0005' THEN 'Lyft' ELSE 'Other' END,
               substring(source_file, length(source_file) - 14, 7)
        FROM bronze_fhvhv
    )
    SELECT service, carrier, month,
           CAST(substring(month, 1, 4) AS INT) AS year,
           COUNT(*) AS rows_raw,
           ROUND(100 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY month), 2) AS share_of_trips
    FROM raw
    GROUP BY service, carrier, month
""")
df_gold.write.format("delta").mode("overwrite").saveAsTable("gold_market_share")

spark.sql("SELECT * FROM gold_market_share ORDER BY month, service, carrier").show(40)

# COMMAND ----------

df_gold = spark.sql("""
    SELECT carrier,
           CAST(substring(month, 1, 4) AS INT) AS year,
           month,
           COUNT(*) AS trips_clean,
           ROUND(AVG(fare), 2) AS avg_fare,
           ROUND(AVG(fare_per_mile), 2) AS avg_fare_per_mile,
           ROUND(percentile_approx(fare_per_mile, 0.5), 2) AS median_fare_per_mile,
           ROUND(AVG(distance), 2) AS avg_distance,
           ROUND(AVG(duration_min), 1) AS avg_duration_min,
           ROUND(AVG(CAST(airport_trip AS INT)) * 100, 2) AS airport_pct
    FROM silver_trips
    GROUP BY carrier, CAST(substring(month, 1, 4) AS INT), month
""")
df_gold.write.format("delta").mode("overwrite").saveAsTable("gold_fare_summary")

spark.sql("SELECT * FROM gold_fare_summary ORDER BY carrier, month").show(40)

# COMMAND ----------

df_gold = spark.sql("""
    SELECT carrier,
           CAST(substring(month, 1, 4) AS INT) AS year,
           airport_trip,
           COUNT(*) AS trips_clean,
           ROUND(AVG(fare), 2) AS avg_fare,
           ROUND(AVG(fare_per_mile), 2) AS avg_fare_per_mile,
           ROUND(AVG(distance), 2) AS avg_distance
    FROM silver_trips
    GROUP BY carrier, CAST(substring(month, 1, 4) AS INT), airport_trip
""")
df_gold.write.format("delta").mode("overwrite").saveAsTable("gold_airport_summary")

spark.sql("SELECT * FROM gold_airport_summary ORDER BY carrier, year, airport_trip").show(40)

# COMMAND ----------

df_gold = spark.sql("""
    SELECT service, carrier,
           CAST(substring(month, 1, 4) AS INT) AS year,
           CAST(substring(month, 6, 2) AS INT) AS month_num,
           dayofweek(pickup_time) AS day_of_week,
           CAST(dayofweek(pickup_time) IN (1, 7) AS INT) AS is_weekend,
           hour, pu_zone, do_zone, distance, duration_min,
           CAST(airport_trip AS INT) AS airport_trip,
           fare, fare_per_mile
    FROM silver_trips
    WHERE (service = 'yellow' AND rand(587) < 0.10)
       OR (service = 'fhvhv'  AND rand(587) < 0.03)
       OR  service = 'green'
""")
df_gold.write.format("delta").mode("overwrite").saveAsTable("gold_ml_features")

spark.sql("""
    SELECT service, carrier, year, COUNT(*) AS rows
    FROM gold_ml_features GROUP BY service, carrier, year ORDER BY service, carrier, year
""").show(40)