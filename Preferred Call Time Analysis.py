#!/usr/bin/env python
# coding: utf-8

# In[ ]:



#Preferred Call Time Analysis
# ----------------------------- Loading Packages ---------------------------------
import pandas as pd
import psycopg2
from sqlalchemy import create_engine
import re
import datetime

# -------------------------- Defining Static Parameters --------------------------
user = "xxxxxx"
pwd = "xxxxxx"
port = xxxxxx
host = ‘xxxxxx.rds.amazonaws.com"
dbname = "xxxxxx"  # Ensure correct quoting for hyphenated DB names if needed

# -------------------------- Creating Connection Engine --------------------------
engine = create_engine(f'postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{dbname}')

# --------------------- Query: Registration Data from DNA -----------------------
regs_query = """
SELECT  
    survey_id as id,
    main_contact AS phone, 
    start AS sales_date, 
    preferred_time_to_be_called,  
    last_call_time as call_max_date, 
    country, 
    processing_date AS sample_date
FROM xxxxxx.sales_verification 
WHERE start >= '2025-01-01'
and verification_type = 'SALES_VERIFICATION';
"""

# --------------------------- Fetching Data into DataFrame -----------------------
preferred_time_call_data = pd.read_sql_query(regs_query, con=engine)

# Remove any non-numeric characters from 'id' and cast the column to string type
preferred_time_call_data['id'] = preferred_time_call_data['id'].astype(str).str.replace(r'\D', '', regex=True).astype(str)

#Remove duplicates
preferred_time_call_data = preferred_time_call_data.drop_duplicates(subset='phone', keep='first')

#Remove unwanted characters
preferred_time_call_data['phone'] = preferred_time_call_data['phone'].astype(str).str.extract('(\d+)', expand=False)

def normalize_time_string(val):
    if pd.isnull(val):
        return None
    val = str(val).upper().strip()

    # Replace various types of dashes with standard hyphen
    val = re.sub(r'[–—−â€“]', '-', val)

    # Replace NOON with 12PM
    val = val.replace('NOON', '12PM')

    # Remove extra spaces
    val = re.sub(r'\s+', '', val)

    return val

def categorize_time_range(val):
    val = normalize_time_string(val)

    if not val:
        return 'UNSPECIFIED'

    # Morning buckets
    if re.search(r'7AM-8AM', val) or 'MORNING' in val.upper():
        return 'MORNING 7AM-8AM'
    if re.search(r'8AM-9AM', val):
        return 'MORNING 8AM-9AM'
    if re.search(r'9AM-10AM', val):
        return 'MORNING 9AM-10AM'
    if re.search(r'10AM-11AM', val):
        return 'MORNING 10AM-11AM'
    if re.search(r'11AM-12PM', val):
        return 'MORNING 11AM-12PM'

    # Midday buckets
    if re.search(r'12PM-1PM', val) or 'MID' in val.upper():
        return 'MID 12PM-1PM'
    if re.search(r'1PM-2PM', val):
        return 'MID 1PM-2PM'
    if re.search(r'2PM-3PM', val):
        return 'MID 2PM-3PM'
    if re.search(r'3PM-4PM', val):
        return 'MID 3PM-4PM'

    # Evening buckets
    if re.search(r'5PM-6PM', val) or 'EVENING' in val.upper():
        return 'EVENING 5PM-6PM'
    if re.search(r'6PM-7PM', val):
        return 'EVENING 6PM-7PM'
    if re.search(r'7PM-8PM', val):
        return 'EVENING 7PM-8PM'

    # Night buckets
# Night bucket: 8PM and above (wraps through midnight until 7AM)
    if re.search(r'(8|9|10|11)PM', val) or re.search(r'(12|1|2|3|4|5|6)AM', val):
        return 'NIGHT 8PM-7AM'
        
    return 'UNSPECIFIED'

    
preferred_time_call_data['preferred_time_to_be_called'] = preferred_time_call_data['preferred_time_to_be_called'].apply(categorize_time_range)

preferred_time_call_data['preferred_time_to_be_called'] = preferred_time_call_data['preferred_time_to_be_called'].str.replace(r'[–—−â€“]', '-', regex=True)

# preferred_time_call_data.to_csv("s3://prod-analytics-burn-s3/3CX/preferred_time_call_data.csv", index=False)

# ------------------ Loading Calls Data ------------------

# ------------------ Create SQLAlchemy Engine ------------------
nexus_engine = create_engine(
    f'postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{dbname}'
)

# ------------------ Define SQL Query for Selected Columns ------------------
call_query = """
SELECT id, created_at, phone, sub_disposition, disposition_name, country_id 
FROM calls_callers_view c
WHERE type = 'BIOMASS VERIFICATION' 
and business = 'BIOMASS'
and created_at >= '2025-01-01';
"""

# ------------------ Load Data into DataFrame ------------------
call_data = pd.read_sql_query(call_query, con=nexus_engine)

# Step 5: Clean phone numbers (remove non-digit characters)
call_data['phone'] = call_data['phone'].astype(str).str.extract('(\d+)', expand=False)

#Add country name column
country_map = {
    70: "Somalia",
    71: "Senegal",
    72: "Puntland",
    73: "Nigeria",
    74: "DRC",
    1: "Kenya",
    2: "Tanzania",
    5: "Mozambique",
    6: "Ghana",
    35: "Zambia",
    101: "Uganda",
    44: "Malawi" 
}

call_data["country_name"] = call_data["country_id"].map(country_map)

preferred_time_call_data = preferred_time_call_data.drop_duplicates(subset=['phone'])


#get column preferred_time_to_be_called
call_data['preferred_time_to_be_called'] = call_data['phone'].map(
    preferred_time_call_data.drop_duplicates(subset=['phone'])
    .set_index('phone')['preferred_time_to_be_called']
)

# call_data.to_csv("s3:/xxxxxx/3CX/call_data.csv", index=False)
# preferred_time_call_data.to_csv("s3://xxxxxx/3CX/preferred_time_call_data.csv", index=False)

#create dailed date and dailed disposition_name
# Ensure 'created_at' is in datetime format
call_data['created_at'] = pd.to_datetime(call_data['created_at'])

# Create new columns
call_data['dialed_date'] = call_data['created_at'].dt.date
call_data['dialed_time'] = call_data['created_at'].dt.time

# Define time windows (lower bounds inclusive, upper exclusive)
time_windows = {
    'MORNING': (datetime.time(7, 0), datetime.time(11, 0)),
    'MID':     (datetime.time(12, 0), datetime.time(16, 0)),
    'EVENING': (datetime.time(17, 0), datetime.time(20, 0)),
    'ABOVE 8PM': (datetime.time(20, 0), datetime.time(23, 59, 59)),
}

# Function to parse time string to datetime.time
def parse_time_str(time_str):
    time_str = time_str.strip().upper().replace('NOON', 'PM')  # Handle '12NOON' if any
    if 'AM' in time_str or 'PM' in time_str:
        try:
            return datetime.datetime.strptime(time_str, '%I%p').time()
        except:
            try:
                return datetime.datetime.strptime(time_str, '%I:%M%p').time()
            except:
                return None
    return None

# Function to extract time range from preferred string
def extract_time_range(preferred_time):
    if not isinstance(preferred_time, str):
        return None, None
    
    preferred_time = preferred_time.strip().upper()
    
    # Handle special labels directly
    if preferred_time.startswith('MORNING'):
        return time_windows['MORNING']
    elif preferred_time.startswith('MID'):
        return time_windows['MID']
    elif preferred_time.startswith('EVENING'):
        return time_windows['EVENING']
    
    # Try to extract raw range like '8AM-9AM' or '12PM - 1PM'
    if '-' in preferred_time:
        parts = preferred_time.replace(' ', '').split('-')
        if len(parts) == 2:
            start = parse_time_str(parts[0])
            end = parse_time_str(parts[1])
            return start, end
    return None, None

# Main function to check if call was made in preferred time
def check_preferred_time(row):
    preferred_time = row.get('preferred_time_to_be_called')
    dialed_time = row.get('dialed_time')
    
    if pd.isnull(preferred_time) or pd.isnull(dialed_time):
        return 'No'
    
    start_time, end_time = extract_time_range(preferred_time)
    
    if not start_time or not end_time:
        return 'No'
    
    # Normalize ranges like 8PM-9PM
    if start_time <= dialed_time < end_time:
        return 'Yes'
    else:
        return 'No'

# Apply function
call_data['called_at_preferred_time'] = call_data.apply(check_preferred_time, axis=1)

# Ensure created_at is in datetime format
call_data['created_at'] = pd.to_datetime(call_data['created_at'])

# ------------------- Define unreachable patterns -------------------
unreachable_patterns = [
    "Disconnect", "I.T downtime", "Not In Service", "Number Busy", 
    "Number switched off", "Out of Service", "Unanswered", "Voice Mail", "Unreachable"
]

# ------------------- Create Helper Column for Unreachables -------------------
call_data['is_unreachable'] = call_data['disposition_name'].str.contains(
    '|'.join(unreachable_patterns), case=False, na=False
)

# ------------------- Get Recent Disposition per Phone -------------------
recent_dispositions = (
    call_data.sort_values('created_at')
    .groupby('phone', as_index=False)
    .last()[['phone', 'sub_disposition']]
    .rename(columns={'sub_disposition': 'Recent_Disposition'})
)

# ------------------- Count Unreachables per Phone -------------------
unreachables_count = (
    call_data[call_data['is_unreachable']]
    .groupby('phone')
    .size()
    .reset_index(name='Unreachables')
)

# ------------------- Count Reachables per Phone -------------------
reachables_count = (
    call_data[~call_data['is_unreachable']]
    .groupby('phone')
    .size()
    .reset_index(name='Reachables')
)

# ------------------- Count Preferred Call Times (Yes) per Phone -------------------
preferred_count = (
    call_data[call_data['called_at_preferred_time'] == 'Yes']
    .groupby('phone')
    .size()
    .reset_index(name='No_of_Preffered_Call_Times')
)

# --- Call_attempts ---
call_attempts_count = call_data.groupby('phone').size().reset_index(name='call_attempts_made')

# Ensure created_at is in datetime format
call_data['created_at'] = pd.to_datetime(call_data['created_at'])
call_data_sorted = call_data.sort_values('created_at')


# Step 1: Sort by phone and created_at to get first call per phone
first_call_info = (
    call_data_sorted
    .groupby('phone', as_index=False)
    .first()[['phone', 'created_at', 'sub_disposition']]
    .rename(columns={
        'created_at': 'Actual_Call_Time (first_call_time)',
        'sub_disposition': 'First_Call_Outcome'
    })
)

# --- Merge all metrics into summary table ---
call_data_summary = (
    recent_dispositions
    .merge(unreachables_count, on='phone', how='left')
    .merge(reachables_count, on='phone', how='left')  # added here
    .merge(preferred_count, on='phone', how='left')
    .merge(call_attempts_count, on='phone', how='left')
    .merge(first_call_info, on='phone', how='left')
)


# ------------------- Fill NaN with 0 for Count Columns -------------------
call_data_summary[['Unreachables', 'No_of_Preffered_Call_Times', 'Reachables']] = (
    call_data_summary[['Unreachables', 'No_of_Preffered_Call_Times', 'Reachables']]
    .fillna(0)
    .astype(int)
)

# #ADD COUNTRY COLUMN
# Create a mapping from phone to country_name (unique values only)
phone_country_map = call_data.drop_duplicates(subset='phone').set_index('phone')['country_name']

# Map directly instead of merging
call_data_summary['country_name'] = call_data_summary['phone'].map(phone_country_map)

#create column First_Time_Called_A_Preferred_Time?
import pandas as pd

# ------------------- Define preferred time mapping function -------------------
def map_time_to_period(dt):
    hour = dt.hour
    if 7 <= hour <= 11:
        return "MORNING 7AM-11AM"
    elif 17 <= hour <= 20:
        return "EVENING 5PM-8PM"
    elif 12 <= hour <= 16:
        return "MID 12PM-4PM"
    elif hour > 20:
        return "ABOVE 8PM"
    else:
        return "OTHER"  # in case there are records outside these ranges

# ------------------- Ensure datetime format -------------------
call_data['created_at'] = pd.to_datetime(call_data['created_at'], errors='coerce')

# ------------------- Get first time called for each phone -------------------
first_call_time = (
    call_data.groupby('phone', as_index=False)['created_at']
    .min()
    .rename(columns={'created_at': 'first_call_time'})
)

# ------------------- Map to preferred time period -------------------
first_call_time['first_call_period'] = first_call_time['first_call_time'].apply(map_time_to_period)

# ------------------- Merge back to call_data -------------------
call_data = call_data.merge(first_call_time, on='phone', how='left')

# ------------------- Create match column -------------------
call_data['First_Time_Called_A_Preferred_Time?'] = (
    (call_data['first_call_period'].str.strip().str.upper() == call_data['preferred_time_to_be_called'].str.strip().str.upper())
    .astype(int)
)

# ------------------- Aggregate to phone level -------------------
preferred_time_first_call = (
    call_data.groupby('phone')['First_Time_Called_A_Preferred_Time?']
    .max()  # max works because 1 if matched, else 0
    .reset_index()
)

# ------------------- Merge into call_data_summary -------------------
call_data_summary = call_data_summary.merge(preferred_time_first_call, on='phone', how='left')

# Fill NaNs
call_data_summary['First_Time_Called_A_Preferred_Time?'] = call_data_summary['First_Time_Called_A_Preferred_Time?'].fillna(0).astype(int)


# call_data_head = call_data.head(10000)
# call_data_summary.to_csv("s3:/xxxxxx/3CX/call_data_summary.csv", index=False)

##Remove this part
# ------------------ Define SQL Query for Selected Columns ------------------
sales_verifications_query = """
SELECT survey_id as id, main_contact as phone, verification_type
FROM sales_verification
WHERE verification_type = 'SALES_VERIFICATION';
"""
# ------------------ Load Data into DataFrame ------------------
sales_verifications = pd.read_sql_query(sales_verifications_query, con=nexus_engine)

#Clean phone numbers (remove non-digit characters)
sales_verifications['phone'] = sales_verifications['phone'].astype(str).str.extract('(\d+)', expand=False)

# Create mapping dictionary from phone to verification_type
verification_map = dict(zip(sales_verifications["phone"], sales_verifications["verification_type"]))

# Add the verification_type column to call_data_summary using mapping
call_data_summary["verification_type"] = call_data_summary["phone"].map(verification_map)
##Down to this part

# call_data_summary.to_csv("s3://xxxxxx/3CX/call_data_summary.csv", index=False)


# sales_verifications_head = sales_verifications.head(1000)
# sales_verifications_head.to_csv("s3://xxxxxx/3CX/sales_verifications_head.csv", index=False)
# preferred_time_call_data.to_csv("s3://xxxxxx/3CX/preferred_time_call_data.csv", index=False)


# join the tables
preferred_time_call_data = preferred_time_call_data.drop_duplicates(subset='phone').merge(
    call_data_summary.drop_duplicates(subset='phone'),
    on='phone',
    how='outer'
)
preferred_time_call_data.to_csv("s3://xxxxxx/3CX/preferred_time_call_data.csv", index=False)

# Step 4: Reorder columns
ordered_columns = [
    'phone', 'sales_date', 'sample_date', 'preferred_time_to_be_called', 'Actual_Call_Time (first_call_time)', 'First_Call_Outcome',
    'verification_status', 'call_max_date', 'call_attempts_made', 'country_name',
    'phone', 'Recent_Disposition', 'Unreachables', 'No_of_Preffered_Call_Times'
]

# Step 5: Add calculated percentage columns
preferred_time_call_data['%_of_times_called_the_preferred_time'] = preferred_time_call_data['No_of_Preffered_Call_Times'] / preferred_time_call_data['call_attempts_made']
preferred_time_call_data['%_of_times_not_called_the_preferred_time'] = 1 - preferred_time_call_data['%_of_times_called_the_preferred_time']
preferred_time_call_data['%_of_reachable_times'] = 1 - (preferred_time_call_data['Unreachables'] / preferred_time_call_data['call_attempts_made'])

# First, convert to datetime if not already
preferred_time_call_data["Actual_Call_Time (first_call_time)"] = pd.to_datetime(preferred_time_call_data["Actual_Call_Time (first_call_time)"])

# Extract the hour
preferred_time_call_data["call_hour"] = preferred_time_call_data["Actual_Call_Time (first_call_time)"].dt.hour

# Categorize into time blocks
preferred_time_call_data["call_period"] = preferred_time_call_data["call_hour"].apply(
    lambda h: (
        "a_MORNING 7AM-8AM" if 7 <= h < 8 else
        "b_MORNING 8AM-9AM" if 8 <= h < 9 else
        "c_MORNING 9AM-10AM" if 9 <= h < 10 else
        "d_MORNING 10AM-11AM" if 10 <= h < 11 else
        "e_MORNING 11AM-12PM" if 11 <= h < 12 else
        "f_MID 12PM-1PM" if 12 <= h < 13 else
        "g_MID 1PM-2PM" if 13 <= h < 14 else
        "h_MID 2PM-3PM" if 14 <= h < 15 else
        "i_MID 3PM-4PM" if 15 <= h < 16 else
        "j_EVENING 5PM-6PM" if 17 <= h < 18 else
        "k_EVENING 6PM-7PM" if 18 <= h < 19 else
        "l_EVENING 7PM-8PM" if 19 <= h < 20 else
        "m_ABOVE 8PM" if h >= 20 else None
    )
)


#drop column country and rename country name to country
preferred_time_call_data = preferred_time_call_data.drop(columns=["country"])
preferred_time_call_data = preferred_time_call_data.rename(columns={"country_name": "country"})

#ADD Call_Attempts_Category column
preferred_time_call_data["Call_Attempts_Category"] = preferred_time_call_data["call_attempts_made"].apply(
    lambda x: x if x < 10 else "Above_9"
).astype(str)

# Replace any null or missing values in 'preferred_time_to_be_called' with 'UNSPECIFIED', keeping existing values unchanged
preferred_time_call_data['preferred_time_to_be_called'] = preferred_time_call_data['preferred_time_to_be_called'].fillna('UNSPECIFIED')

# Define the mapping in the correct time order
mapping = {
    "MORNING 7AM-8AM": "a_MORNING 7AM-8AM",
    "MORNING 8AM-9AM": "b_MORNING 8AM-9AM",
    "MORNING 9AM-10AM": "c_MORNING 9AM-10AM",
    "MORNING 10AM-11AM": "d_MORNING 10AM-11AM",
    "MORNING 11AM-12PM": "e_MORNING 11AM-12PM",
    "MID 12PM-1PM": "f_MID 12PM-1PM",
    "MID 1PM-2PM": "g_MID 1PM-2PM",
    "MID 2PM-3PM": "h_MID 2PM-3PM",
    "MID 3PM-4PM": "i_MID 3PM-4PM",
    "EVENING 5PM-6PM": "j_EVENING 5PM-6PM",
    "EVENING 6PM-7PM": "k_EVENING 6PM-7PM",
    "EVENING 7PM-8PM": "l_EVENING 7PM-8PM",
    "NIGHT 8PM-7AM": "m_Above 8PM",
    "UNSPECIFIED": "n_UNSPECIFIED"
}

# Apply the mapping to the column
preferred_time_call_data["preferred_time_to_be_called"] = (
    preferred_time_call_data["preferred_time_to_be_called"].replace(mapping)
)

# #save file
preferred_time_call_data.to_parquet("s3://prod-analytics-burn-s3/preferred_call_time/preferred_time_call_data.parquet", index=False)
# preferred_time_call_data.to_csv("s3://prod-analytics-burn-s3/3CX/preferred_time_call_data.csv", index=False)


#Part 2
#Processing the call_attempts categories by call outcomes 
call_attempts_dispostions = call_data[['id', 'phone', 'created_at', 'sub_disposition']]

# Sort by phone and created_at
call_attempts_dispostions = call_attempts_dispostions.sort_values(by=['phone', 'created_at'])

# Number call attempts per phone, cast to string
call_attempts_dispostions['call_attempts_categories'] = (
    call_attempts_dispostions.groupby('phone').cumcount() + 1
).astype(str)

# Rename columns: 'created_at' → 'Call_Datetime' and 'sub_disposition' → 'Call_Status'
call_attempts_dispostions = call_attempts_dispostions.rename(
    columns={
        'created_at': 'Call_Datetime',
        'sub_disposition': 'Call_Status'
    }
)

# Filter to keep only rows where call_attempts_categories is between '1' and '5' (as text)
call_attempts_dispostions = call_attempts_dispostions[
    call_attempts_dispostions['call_attempts_categories'].isin(['1','2','3','4','5'])
]

# Pivot the data so that call_attempts_categories become columns (1,2,3,4,5)
call_attempts_dispostions = call_attempts_dispostions.pivot_table(
    index='phone',
    columns='call_attempts_categories',
    values='Call_Status',
    aggfunc='first'  # take the first value if duplicates exist
).reset_index()

# Optionally rename columns to be cleaner (remove pivot table multiindex)
call_attempts_dispostions.columns.name = None


call_attempts_dispostions.to_parquet("s3://xxxxxx/preferred_call_time/call_attempts_dispostions.parquet", index=False)

#Pushing to the warehouse
# Main processing logic
from pyspark.sql import SparkSession
from pyspark.sql.functions import col
import pandas as pd
import psycopg2

#tz calls
# Initialize Spark session
spark = SparkSession.builder     .appName("S3 Data Transfer to Postgres")     .getOrCreate()

# Define the S3 file path
file_path = "s3://xxxxx/preferred_call_time/preferred_time_call_data.parquet"

# Read the PARQUET file into a Spark DataFrame
df = spark.read.format("parquet")     .option("header", "true")     .option("inferSchema", "true")     .load(file_path)

# Print schema to identify column positions and names
df.printSchema()

from pyspark.sql.functions import col
from pyspark.sql.types import StringType, DoubleType, DateType

# 1. Convert to DateType
date_columns = ['sales_date', 'sample_date', 'call_max_date']
for col_name in date_columns:
    if col_name in df.columns:
        df = df.withColumn(col_name, col(col_name).cast(DateType()))

# 2. Convert numeric-looking columns to DoubleType
numeric_columns = [
    'call_attempts',
    'Unreachables',
    'No_of_Preffered_Call_Times'
]

for col_name in numeric_columns:
    if col_name in df.columns:
        df = df.withColumn(col_name, col(col_name).cast(DoubleType()))

# 3. Convert text columns to StringType
text_columns = ['phone', 'Recent_Disposition', 'verification_status', 'First_Call_Outcome', 'country_name', 'Call_Attempts_Category']  # update as needed
for col_name in text_columns:
    if col_name in df.columns:
        df = df.withColumn(col_name, col(col_name).cast(StringType()))

# # Actual_Call_Time (first_call_time) make datetime
from pyspark.sql.functions import to_timestamp

df = df.withColumn("Actual_Call_Time (first_call_time)", to_timestamp("Actual_Call_Time (first_call_time)"))

from pyspark.sql import functions as F

df = df.withColumn(
    "Call_Attempts_Category",
    F.when(F.col("Call_Attempts_Category").rlike(r'^\d+\.0$'),
           F.regexp_replace(F.col("Call_Attempts_Category"), r'\.0$', ''))
     .otherwise(F.col("Call_Attempts_Category"))
)


# Target PostgreSQL database connection properties
target_db_properties = {
    "hostname": "xxxxx.rds.amazonaws.com",
    "port": "xxxxx",
    "database": "xxxxx",
    "user": "dna_user",
    "password": "xxxxx",
    "driver": "org.postgresql.Driver"
}

# Connect to the target PostgreSQL database
conn = psycopg2.connect(
    dbname=target_db_properties["database"],
    user=target_db_properties["user"],
    password=target_db_properties["password"],
    host=target_db_properties["hostname"],
    port=target_db_properties["port"]
)
cur = conn.cursor()

# Truncate the target table if it exists
try:
    cur.execute("TRUNCATE TABLE dna.preferred_time_call_data")
    conn.commit()
except Exception as e:
    print(f"An error occurred while truncating the table: {e}")
    conn.rollback()

# Build the JDBC URL for the target database
target_jdbc_url = f"jdbc:postgresql://{target_db_properties['hostname']}:{target_db_properties['port']}/{target_db_properties['database']}"

# Write data to the target PostgreSQL database
df.write     .format("jdbc")     .option("url", target_jdbc_url)     .option("dbtable", "dna.preferred_time_call_data")     .option("user", target_db_properties["user"])     .option("password", target_db_properties["password"])     .option("driver", target_db_properties["driver"])     .mode("overwrite")     .save()

# Close the connection
cur.close()
conn.close()


#Lets also push call attempts dispositions data
# Define the S3 file path
file_path = "s3://xxxxx/preferred_call_time/call_attempts_dispostions.parquet"

# Read the PARQUET file into a Spark DataFrame
df = spark.read.format("parquet")     .option("header", "true")     .option("inferSchema", "true")     .load(file_path)

# Print schema to identify column positions and names
df.printSchema()


# Connect to the target PostgreSQL database
conn = psycopg2.connect(
    dbname=target_db_properties["database"],
    user=target_db_properties["user"],
    password=target_db_properties["password"],
    host=target_db_properties["hostname"],
    port=target_db_properties["port"]
)
cur = conn.cursor()

# Truncate the target table if it exists
try:
    cur.execute("TRUNCATE TABLE dna.call_attempts_dispostions")
    conn.commit()
except Exception as e:
    print(f"An error occurred while truncating the table: {e}")
    conn.rollback()

# Build the JDBC URL for the target database
target_jdbc_url = f"jdbc:postgresql://{target_db_properties['hostname']}:{target_db_properties['port']}/{target_db_properties['database']}"

# Write data to the target PostgreSQL database
df.write     .format("jdbc")     .option("url", target_jdbc_url)     .option("dbtable", "dna.call_attempts_dispostions")     .option("user", target_db_properties["user"])     .option("password", target_db_properties["password"])     .option("driver", target_db_properties["driver"])     .mode("overwrite")     .save()

# Close the connection
cur.close()
conn.close()

# Stop the Spark session
spark.stop()

