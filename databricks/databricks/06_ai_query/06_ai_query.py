# Databricks notebook source
# MAGIC %md
# MAGIC ##Notebook: Setup and Settings
# MAGIC Setup connects to my tables. Settings picks the two models and the 9 allowed zone types.

# COMMAND ----------

spark.sql("USE CATALOG workspace")
spark.sql("USE SCHEMA uber_effect")

MAIN_MODEL = "databricks-meta-llama-3-3-70b-instruct"
SMALL_MODEL = "databricks-meta-llama-3-1-8b-instruct"
ALLOWED = ["business_district", "tourist_area", "nightlife_entertainment", "residential",
           "transit_hub", "airport", "park_outdoor", "industrial_port", "other"]
allowed_sql = ", ".join(f"'{a}'" for a in ALLOWED)

# COMMAND ----------

# MAGIC %md
# MAGIC ##Step 0: the open question
# MAGIC
# MAGIC
# MAGIC My first try was an open question. The answers were long paragraphs, so I couldn't count or join them.

# COMMAND ----------

spark.sql(f"""
    SELECT location_id, zone,
           ai_query('{MAIN_MODEL}', concat('What kind of place is this NYC taxi zone? Zone name: ', zone, '. Borough: ', borough, '.')) AS first_attempt_answer
    FROM silver_zone_lookup
    WHERE location_id IN (1, 4, 13, 43, 79, 132, 138, 161, 186, 230, 236, 249)
    ORDER BY location_id
""").show(12, truncate=100)

# COMMAND ----------

# MAGIC %md
# MAGIC ##Step 1: label all 263 zones
# MAGIC
# MAGIC So I gave the model a fixed list of 9 types and told it to pick one. This step labels all 263 zones and saves them as gold_zone_types.

# COMMAND ----------


def label_zones(model):
    prompt = ("Classify this NYC taxi zone into exactly one category from this list: "
              + ", ".join(ALLOWED) + ". Reply with only the category name and nothing else.")
    return spark.sql(f"""
        WITH answered AS (
            SELECT location_id, borough, zone,
                   ai_query('{model}', concat('{prompt} Zone name: ', zone, '. Borough: ', borough, '.')) AS raw_answer
            FROM silver_zone_lookup
            WHERE location_id BETWEEN 1 AND 263
        )
        SELECT location_id, borough, zone, raw_answer,
               CASE WHEN lower(regexp_replace(trim(raw_answer), '[^a-zA-Z_]', '')) IN ({allowed_sql})
                    THEN lower(regexp_replace(trim(raw_answer), '[^a-zA-Z_]', ''))
                    ELSE 'unlabeled' END AS zone_type
        FROM answered
    """)

# Run the labeling with the main model and save the result
df_main = label_zones(MAIN_MODEL)
df_main.write.format("delta").mode("overwrite").saveAsTable("gold_zone_types")

# Count zones by type and display the result 
spark.sql("SELECT zone_type, COUNT(*) AS zones FROM gold_zone_types GROUP BY zone_type ORDER BY zones DESC").show()

# COMMAND ----------

# MAGIC %md
# MAGIC ##Live call
# MAGIC Here's one zone as an example. It takes about 3 seconds. The same call over all 263 zones built the table.

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT ai_query(
# MAGIC   'databricks-meta-llama-3-3-70b-instruct',
# MAGIC   'Pick one type for this NYC taxi zone: airport, business_district, residential, tourist_area, nightlife_entertainment, park_outdoor, industrial_port, transit_hub, other. Zone: Times Sq/Theatre District. Answer with the type only.'
# MAGIC ) AS zone_type

# COMMAND ----------

# MAGIC %md
# MAGIC ##Step 2: checks
# MAGIC
# MAGIC I checked the results. Zero zones came out unlabeled, and the three airports were labeled airport.
# MAGIC
# MAGIC

# COMMAND ----------

# Show the label the model gave to zones 
spark.sql("""
    SELECT location_id, zone, borough, zone_type
    FROM gold_zone_types
    WHERE location_id IN (1, 132, 138, 161, 230, 236, 43, 79, 4, 13, 186, 249)
    ORDER BY location_id
""").show(30, truncate=False)

spark.sql("SELECT location_id, zone, raw_answer FROM gold_zone_types WHERE zone_type = 'unlabeled'").show(20, truncate=False)


# COMMAND ----------

# MAGIC %md
# MAGIC ##Step 3: second model 
# MAGIC
# MAGIC I also ran a smaller model as a check, and the two agreed on 88% of zones.
# MAGIC
# MAGIC

# COMMAND ----------

df_small = label_zones(SMALL_MODEL).select("location_id", "zone", "zone_type").withColumnRenamed("zone_type", "small_model_type")
df_small.createOrReplaceTempView("small_labels")

spark.sql("""
    SELECT COUNT(*) AS zones,
           SUM(CASE WHEN g.zone_type = s.small_model_type THEN 1 ELSE 0 END) AS agree,
           ROUND(100 * AVG(CASE WHEN g.zone_type = s.small_model_type THEN 1 ELSE 0 END), 1) AS pct_agree
    FROM gold_zone_types g JOIN small_labels s USING (location_id)
""").show()

spark.sql("""
    SELECT g.location_id, g.zone, g.zone_type AS big_model, s.small_model_type AS small_model
    FROM gold_zone_types g JOIN small_labels s USING (location_id)
    WHERE g.zone_type <> s.small_model_type
    ORDER BY g.location_id
""").show(40, truncate=False)

# COMMAND ----------

# MAGIC %md
# MAGIC ##Step 4: Share of trips by zone type
# MAGIC With the zone types, I can now count each carrier's share of pickups in each kind of place. Uber's share in business districts went from 38% in 2019 to 55% in 2024, and at airports from 38% to 53%.

# COMMAND ----------

df_gold = spark.sql("""
    WITH counts AS (
        SELECT CAST(substring(t.month, 1, 4) AS INT) AS year,
               z.zone_type AS pickup_zone_type,
               t.carrier,
               COUNT(*) AS trips_clean
        FROM silver_trips t
        JOIN gold_zone_types z ON t.pu_zone = z.location_id
        GROUP BY CAST(substring(t.month, 1, 4) AS INT), z.zone_type, t.carrier
    )
    -- carrier's percentage of the trips 
    SELECT year, pickup_zone_type, carrier, trips_clean,
           ROUND(100 * trips_clean / SUM(trips_clean) OVER (PARTITION BY year, pickup_zone_type), 2) AS share_in_zone_type
    FROM counts
""")
df_gold.write.format("delta").mode("overwrite").saveAsTable("gold_share_by_zone_type")

# aved as gold_share_by_zone_type
spark.sql("""
    SELECT * FROM gold_share_by_zone_type
    WHERE pickup_zone_type IN ('business_district', 'tourist_area', 'residential', 'airport')
    ORDER BY pickup_zone_type, year, carrier
""").show(80)

# COMMAND ----------

# MAGIC %md
# MAGIC ##Step 5: Table for Teslim's models
# MAGIC This builds a sample of trips and adds the weather and the pickup and dropoff zone types. It's the table Teslim trains his models on.

# COMMAND ----------

df_gold = spark.sql("""
    SELECT t.service, t.carrier,
           CAST(substring(t.month, 1, 4) AS INT) AS year,
           CAST(substring(t.month, 6, 2) AS INT) AS month_num,
           to_date(t.pickup_time) AS trip_date,
           dayofweek(t.pickup_time) AS day_of_week,
           CAST(dayofweek(t.pickup_time) IN (1, 7) AS INT) AS is_weekend,
           t.hour, t.pu_zone, t.do_zone,
           pz.zone_type AS pu_zone_type, dz.zone_type AS do_zone_type,   -- the new AI feature
           t.distance, t.duration_min,
           CAST(t.airport_trip AS INT) AS airport_trip,
           w.temp_max_c, w.temp_min_c, w.precip_mm, w.snow_cm,           -- the weather that day
           CAST(w.rain_day AS INT) AS rain_day,
           t.fare, t.fare_per_mile
    FROM silver_trips t
    LEFT JOIN gold_zone_types pz ON t.pu_zone = pz.location_id
    LEFT JOIN gold_zone_types dz ON t.do_zone = dz.location_id
    LEFT JOIN silver_weather w ON to_date(t.pickup_time) = w.date
    -- Keep a random sample: 10% of yellow, 3% of Uber/Lyft, all of green (the same as Phase 2)
    WHERE (t.service = 'yellow' AND rand(587) < 0.10)
       OR (t.service = 'fhvhv'  AND rand(587) < 0.03)
       OR  t.service = 'green'
""")
df_gold.write.format("delta").mode("overwrite").saveAsTable("gold_ml_features_enriched")

spark.sql("SELECT COUNT(*) AS rows, SUM(CASE WHEN rain_day IS NULL THEN 1 ELSE 0 END) AS no_weather, "
          "SUM(CASE WHEN pu_zone_type IS NULL THEN 1 ELSE 0 END) AS no_zone_type FROM gold_ml_features_enriched").show()

# COMMAND ----------

# MAGIC %md
# MAGIC

# COMMAND ----------

# MAGIC %md
# MAGIC ##Step 6: Model-written summary
# MAGIC This is a second use of ai_query, on text instead of zones. I give the model the market share numbers and ask it to describe the change in two sentences. I checked its answer against the real numbers.

# COMMAND ----------

spark.sql(f"""
    WITH by_year AS (
        SELECT year, carrier, ROUND(100 * SUM(rows_raw) / SUM(SUM(rows_raw)) OVER (PARTITION BY year), 1) AS pct
        FROM gold_market_share
        GROUP BY year, carrier
    ),
    text AS (
        SELECT concat_ws('; ', collect_list(concat(year, ' ', carrier, ' ', pct, '%'))) AS facts FROM by_year
    )

    SELECT ai_query('{MAIN_MODEL}',
                    concat('These are shares of NYC taxi and ride-hail trips by year and carrier (June to August only): ',
                           facts, '. Write two plain sentences describing how the shares changed. Use only these numbers.')) AS summary
    FROM text
""").show(truncate=False)