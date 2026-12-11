# Databricks notebook source
from pyspark.sql import functions as F

spark.sql("USE CATALOG workspace")
spark.sql("USE SCHEMA uber_effect")

display(spark.sql("SELECT current_catalog(), current_schema()"))

spark.sql("CREATE VOLUME IF NOT EXISTS raw")

catalog = spark.sql("SELECT current_catalog()").first()[0]
schema = spark.sql("SELECT current_schema()").first()[0]
VOLUME_PATH = f"/Volumes/{catalog}/{schema}/raw"
print(f"Using: {VOLUME_PATH}")

# COMMAND ----------

display(dbutils.fs.ls(VOLUME_PATH))

SERVICES = ["yellow", "green", "fhvhv"]
MONTHS = ["2019-06", "2019-07", "2019-08",
          "2024-06", "2024-07", "2024-08",
          "2025-06", "2025-07", "2025-08"]
ONLY_MONTHS = None            
months = ONLY_MONTHS or MONTHS

# COMMAND ----------

def align_types(df, table):
    existing = {f.name: f.dataType.simpleString() for f in spark.table(table).schema.fields}
    cols = []
    for f in df.schema.fields:
        want, have = existing.get(f.name), f.dataType.simpleString()
        if want and want != have:
            print(f"    type change in {f.name}: {have} -> {want}")
            cols.append(F.expr(f"try_cast(`{f.name}` AS {want})").alias(f.name))
        else:
            cols.append(F.col(f.name))
    return df.select(*cols)

RUN_FALLBACK = True          
if RUN_FALLBACK:
    for service in SERVICES:
        table = f"bronze_{service}"
        spark.sql(f"DROP TABLE IF EXISTS {table}")
        first = True
        for m in months:
            df = (spark.read.parquet(f"{VOLUME_PATH}/{service}_tripdata_{m}.parquet")
                  .withColumn("source_file", F.col("_metadata.file_name"))
                  .withColumn("ingested_at", F.current_timestamp()))
            if not first:
                df = align_types(df, table)
            df.write.format("delta").mode("append").option("mergeSchema", "true").saveAsTable(table)
            first = False
            print(f"[done] {service} {m}")

# COMMAND ----------

df_bronze = spark.table("bronze_fhvhv")
df_bronze.printSchema()

for service in SERVICES:
    display(spark.table(f"bronze_{service}").groupBy("source_file").count().orderBy("source_file"))

total = sum(spark.table(f"bronze_{s}").count() for s in SERVICES)
print(f"Total raw rows: {total:,}")