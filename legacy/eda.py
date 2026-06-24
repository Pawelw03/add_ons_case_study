import pandas as pd
import sqlite3

print("Loading data...")
calendar = pd.read_csv('calendar.csv')
instances = pd.read_csv('instances.csv')
partners = pd.read_csv('partners.csv')
periods = pd.read_csv('periods.csv')

print("\n--- Instances Summary ---")
print(instances['ADD_ON_NAME'].value_counts(dropna=False))
print("\nPayment Period Units:")
print(instances['PAYMENT_PERIOD_UNIT'].value_counts(dropna=False))

print("\n--- Periods Summary ---")
print(periods['PERIOD_PAYMENT_STATUS'].value_counts(dropna=False))
print(periods['IS_TRIAL_PERIOD'].value_counts(dropna=False))

# Let's create a sqlite db to run some SQL tests
conn = sqlite3.connect('fresha.db')
calendar.to_sql('calendar', conn, index=False, if_exists='replace')
instances.to_sql('instances', conn, index=False, if_exists='replace')
partners.to_sql('partners', conn, index=False, if_exists='replace')
periods.to_sql('periods', conn, index=False, if_exists='replace')

print("\n--- Example Queries ---")
q1 = """
SELECT COUNT(*), COUNT(DISTINCT ADD_ON_INSTANCE_ID) FROM periods;
"""
print("Periods count vs distinct instances:", pd.read_sql(q1, conn))

q2 = """
SELECT MIN(ACTIVE_FROM), MAX(ACTIVE_TO) FROM periods;
"""
print("Date range:", pd.read_sql(q2, conn))
