# Databricks notebook source
spark.sql("USE CATALOG workspace")
spark.sql("USE SCHEMA uber_effect")

catalog = spark.sql("SELECT current_catalog()").first()[0]
schema = spark.sql("SELECT current_schema()").first()[0]
VOLUME_PATH = f"/Volumes/{catalog}/{schema}/raw"
print(f"Using: {VOLUME_PATH}")
display(dbutils.fs.ls(VOLUME_PATH))

# COMMAND ----------

df_bronze = (spark.read.option("header", "false").option("inferSchema", "false")
             .csv(f"{VOLUME_PATH}/open-meteo-40.74N74.04W32m.csv"))
df_bronze.write.format("delta").mode("overwrite").saveAsTable("bronze_weather")

spark.table("bronze_weather").show(8, truncate=False)

# COMMAND ----------

df_silver = spark.sql("""
    SELECT CAST(_c0 AS DATE)    AS date,
           CAST(_c1 AS DOUBLE)  AS temp_max_c,
           CAST(_c2 AS DOUBLE)  AS temp_min_c,
           CAST(_c3 AS DOUBLE)  AS precip_mm,
           CAST(_c4 AS DOUBLE)  AS snow_cm,
           (CAST(_c1 AS DOUBLE) + CAST(_c2 AS DOUBLE)) / 2 AS temp_avg_c,
           CAST(_c3 AS DOUBLE) >= 1.0 AS rain_day,
           CAST(_c4 AS DOUBLE) > 0    AS snow_day
    FROM bronze_weather
    WHERE _c0 RLIKE '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
""")
df_silver.write.format("delta").mode("overwrite").saveAsTable("silver_weather")

spark.sql("SELECT COUNT(*) AS days, MIN(date) AS first_day, MAX(date) AS last_day, "
          "SUM(CAST(rain_day AS INT)) AS rain_days, SUM(CAST(snow_day AS INT)) AS snow_days "
          "FROM silver_weather").show()
spark.sql("SELECT * FROM silver_weather ORDER BY date LIMIT 5").show()

# COMMAND ----------

df_zones = (spark.read.option("header", "true").csv(f"{VOLUME_PATH}/taxi_zone_lookup.csv")
            .selectExpr("CAST(LocationID AS INT) AS location_id", "Borough AS borough",
                        "Zone AS zone", "service_zone"))
df_zones.write.format("delta").mode("overwrite").saveAsTable("silver_zone_lookup")

spark.sql("SELECT * FROM silver_zone_lookup WHERE location_id IN (1, 132, 138, 161, 264, 265)").show(truncate=False)

# COMMAND ----------

df_gold = spark.sql("""
    SELECT to_date(t.pickup_time) AS trip_date,
           t.carrier,
           COUNT(*) AS trips_clean,
           ROUND(AVG(t.fare), 2) AS avg_fare,
           ROUND(percentile_approx(t.fare_per_mile, 0.5), 2) AS median_fare_per_mile,
           ROUND(AVG(t.distance), 2) AS avg_distance,
           w.temp_max_c, w.temp_min_c, w.precip_mm, w.snow_cm, w.rain_day, w.snow_day
    FROM silver_trips t
    JOIN silver_weather w ON to_date(t.pickup_time) = w.date
    GROUP BY to_date(t.pickup_time), t.carrier,
             w.temp_max_c, w.temp_min_c, w.precip_mm, w.snow_cm, w.rain_day, w.snow_day
""")
df_gold.write.format("delta").mode("overwrite").saveAsTable("gold_daily_trips_weather")

# COMMAND ----------

spark.sql("""
    SELECT year(trip_date) AS year, carrier, rain_day,
           COUNT(*) AS days,
           ROUND(AVG(trips_clean)) AS avg_trips_per_day,
           ROUND(AVG(median_fare_per_mile), 2) AS avg_median_fare_per_mile
    FROM gold_daily_trips_weather
    GROUP BY year(trip_date), carrier, rain_day
    ORDER BY carrier, year, rain_day
""").show(60)