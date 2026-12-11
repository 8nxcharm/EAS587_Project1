# Databricks notebook source
from pyspark.sql.functions import col, expr, lit, when, upper, trim, hour, regexp_extract

spark.sql("USE CATALOG workspace")
spark.sql("USE SCHEMA uber_effect")

AIRPORT_ZONES = [1, 132, 138]            
ONLY_MONTHS = None                     

COLUMN_MAP = {
    "yellow": {"tpep_pickup_datetime": "pickup_time", "tpep_dropoff_datetime": "dropoff_time",
               "PULocationID": "pu_zone", "DOLocationID": "do_zone",
               "trip_distance": "distance", "fare_amount": "fare"},
    "green":  {"lpep_pickup_datetime": "pickup_time", "lpep_dropoff_datetime": "dropoff_time",
               "PULocationID": "pu_zone", "DOLocationID": "do_zone",
               "trip_distance": "distance", "fare_amount": "fare"},
    "fhvhv":  {"hvfhs_license_num": "license", "pickup_datetime": "pickup_time",
               "dropoff_datetime": "dropoff_time", "PULocationID": "pu_zone",
               "DOLocationID": "do_zone", "trip_miles": "distance", "base_passenger_fare": "fare"},
}

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1: Flatten and standardize

# COMMAND ----------

def standardize(service):
    df_bronze = spark.table(f"bronze_{service}")

    df = df_bronze.select(                                            
        col("source_file"),
        *[col(src).alias(dst) for src, dst in COLUMN_MAP[service].items()])

    df = df.withColumn("service", lit(service))
    df = df.withColumn("month", regexp_extract("source_file", r"_(\d{4}-\d{2})\.parquet", 1))

    if service == "fhvhv":                                           
        code = upper(trim(col("license").cast("string")))
        df = df.withColumn("carrier", when(code == "HV0003", "Uber")
                                      .when(code == "HV0005", "Lyft").otherwise("Other")).drop("license")
    else:
        df = df.withColumn("carrier", lit(service.capitalize()))

    df = (df.withColumn("pickup_time", col("pickup_time").cast("timestamp"))     
            .withColumn("dropoff_time", col("dropoff_time").cast("timestamp"))
            .withColumn("distance", col("distance").cast("double"))
            .withColumn("fare", col("fare").cast("double"))
            .withColumn("pu_zone", col("pu_zone").cast("int"))
            .withColumn("do_zone", col("do_zone").cast("int")))

    if ONLY_MONTHS:
        df = df.filter(col("month").isin(ONLY_MONTHS))
    return df.drop("source_file")


def flag_rules(df):
    minutes = (col("dropoff_time").cast("long") - col("pickup_time").cast("long")) / 60
    month_start = expr("to_date(concat(month, '-01'))")
    month_end = expr("add_months(to_date(concat(month, '-01')), 1)")

    missing = (col("pickup_time").isNull() | col("dropoff_time").isNull() | col("pu_zone").isNull()
               | col("do_zone").isNull() | col("distance").isNull() | col("fare").isNull())

    return df.withColumn("failed_rule",
        when(missing, "missing_value")
        .when(~((col("pickup_time") >= month_start) & (col("pickup_time") < month_end)), "pickup_outside_month")
        .when(~(col("dropoff_time") > col("pickup_time")), "dropoff_not_after_pickup")
        .when(~minutes.between(1, 180), "duration_out_of_range")                    # 1 minute to 3 hours
        .when(~((col("distance") > 0) & (col("distance") <= 100)), "distance_out_of_range")
        .when(~col("fare").between(2.5, 500), "fare_out_of_range")                  # a meter starts at $2.50
        .when(~(col("pu_zone").between(1, 263) & col("do_zone").between(1, 263)), "invalid_zone"))


df_flagged = None
for service in ["yellow", "green", "fhvhv"]:
    df = flag_rules(standardize(service))
    df_flagged = df if df_flagged is None else df_flagged.unionByName(df)
df_flagged.createOrReplaceTempView("flagged")

# COMMAND ----------

df_silver = spark.sql(f"""
    SELECT service, carrier, month, pickup_time, dropoff_time, pu_zone, do_zone, distance,
           (CAST(dropoff_time AS LONG) - CAST(pickup_time AS LONG)) / 60 AS duration_min,
           fare,
           fare / distance AS fare_per_mile,
           hour(pickup_time) AS hour,
           (pu_zone IN ({', '.join(map(str, AIRPORT_ZONES))})
            OR do_zone IN ({', '.join(map(str, AIRPORT_ZONES))})) AS airport_trip
    FROM flagged
    WHERE failed_rule IS NULL
""").dropDuplicates(["service", "carrier", "month", "pickup_time", "dropoff_time",
                     "pu_zone", "do_zone", "distance", "fare"])

df_silver.write.format("delta").mode("overwrite").saveAsTable("silver_trips")
print("silver_trips created!")

# COMMAND ----------

df_log = spark.sql("""
    WITH counts AS (
        SELECT service, month,
               COUNT(*) AS rows_raw,
               SUM(CASE WHEN failed_rule = 'missing_value' THEN 1 ELSE 0 END) AS missing_value,
               SUM(CASE WHEN failed_rule = 'pickup_outside_month' THEN 1 ELSE 0 END) AS pickup_outside_month,
               SUM(CASE WHEN failed_rule = 'dropoff_not_after_pickup' THEN 1 ELSE 0 END) AS dropoff_not_after_pickup,
               SUM(CASE WHEN failed_rule = 'duration_out_of_range' THEN 1 ELSE 0 END) AS duration_out_of_range,
               SUM(CASE WHEN failed_rule = 'distance_out_of_range' THEN 1 ELSE 0 END) AS distance_out_of_range,
               SUM(CASE WHEN failed_rule = 'fare_out_of_range' THEN 1 ELSE 0 END) AS fare_out_of_range,
               SUM(CASE WHEN failed_rule = 'invalid_zone' THEN 1 ELSE 0 END) AS invalid_zone,
               SUM(CASE WHEN failed_rule IS NULL THEN 1 ELSE 0 END) AS passed_rules
        FROM flagged
        GROUP BY service, month
    ),
    saved AS (
        SELECT service, month, COUNT(*) AS rows_clean FROM silver_trips GROUP BY service, month
    )
    SELECT c.service, c.month, c.rows_raw, s.rows_clean,
           ROUND(100 * (c.rows_raw - s.rows_clean) / c.rows_raw, 2) AS pct_removed,
           c.missing_value, c.pickup_outside_month, c.dropoff_not_after_pickup,
           c.duration_out_of_range, c.distance_out_of_range, c.fare_out_of_range, c.invalid_zone,
           c.passed_rules - s.rows_clean AS duplicate
    FROM counts c JOIN saved s ON c.service = s.service AND c.month = s.month
""")
df_log.write.format("delta").mode("overwrite").saveAsTable("silver_cleaning_log")
spark.sql("SELECT * FROM silver_cleaning_log ORDER BY service, month").show(30, truncate=False)

# COMMAND ----------

spark.sql("SELECT * FROM silver_cleaning_log WHERE service = 'fhvhv' AND month = '2019-06'").show(truncate=False)
spark.sql("SELECT MIN(pct_removed) AS min_pct, MAX(pct_removed) AS max_pct FROM silver_cleaning_log").show()

spark.sql("""
    SELECT carrier, COUNT(*) AS trips, ROUND(AVG(fare), 2) AS avg_fare
    FROM silver_trips GROUP BY carrier ORDER BY trips DESC
""").show()