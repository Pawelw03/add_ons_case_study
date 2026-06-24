import sqlite3
import pandas as pd

conn = sqlite3.connect('fresha.db')

queries = {}

queries['add_on_periods'] = """
CREATE TEMPORARY VIEW add_on_periods AS
SELECT 
    p.PROVIDER_ID,
    pe.ADD_ON_PERIOD_PK,
    pe.ADD_ON_INSTANCE_ID,
    i.ADD_ON_NAME,
    p.KEY_COUNTRY,
    p.STAFF_SEGMENT,
    p.BUSINESS_TYPE,
    pe.IS_TRIAL_PERIOD,
    pe.PERIOD_PAYMENT_STATUS,
    pe.ACTIVE_FROM,
    pe.ACTIVE_TO,
    pe.PRICE_USD
FROM periods pe
JOIN instances i ON pe.ADD_ON_INSTANCE_ID = i.ADD_ON_INSTANCE_ID
JOIN partners p ON i.PROVIDER_ID = p.PROVIDER_ID;
"""

queries['monthly_add_on_revenue'] = """
CREATE TEMPORARY VIEW monthly_add_on_revenue AS
WITH period_days AS (
    SELECT 
        aop.ADD_ON_PERIOD_PK,
        COUNT(c.CALENDAR_DATE) AS TOTAL_DAYS
    FROM add_on_periods aop
    JOIN calendar c 
        ON c.CALENDAR_DATE >= date(aop.ACTIVE_FROM) 
        AND c.CALENDAR_DATE <= date(aop.ACTIVE_TO)
    GROUP BY aop.ADD_ON_PERIOD_PK
)
SELECT 
    aop.PROVIDER_ID,
    aop.ADD_ON_PERIOD_PK,
    aop.ADD_ON_NAME,
    c.MONTH AS REVENUE_MONTH,
    SUM(aop.PRICE_USD * 1.0 / pd.TOTAL_DAYS) AS REVENUE_VALUE
FROM add_on_periods aop
JOIN period_days pd ON aop.ADD_ON_PERIOD_PK = pd.ADD_ON_PERIOD_PK
JOIN calendar c 
    ON c.CALENDAR_DATE >= date(aop.ACTIVE_FROM) 
    AND c.CALENDAR_DATE <= date(aop.ACTIVE_TO)
WHERE aop.PERIOD_PAYMENT_STATUS = 'paid'
GROUP BY 
    aop.PROVIDER_ID,
    aop.ADD_ON_PERIOD_PK,
    aop.ADD_ON_NAME,
    c.MONTH;
"""

queries['q_free_trial_conversion'] = """
WITH trial_users AS (
    SELECT 
        PROVIDER_ID, 
        ADD_ON_NAME, 
        ADD_ON_INSTANCE_ID,
        KEY_COUNTRY,
        BUSINESS_TYPE,
        MIN(ACTIVE_FROM) as trial_start,
        MAX(ACTIVE_TO) as trial_end
    FROM add_on_periods
    WHERE IS_TRIAL_PERIOD = 'True' OR IS_TRIAL_PERIOD = 1
    GROUP BY 1, 2, 3, 4, 5
),
paid_users AS (
    SELECT 
        PROVIDER_ID, 
        ADD_ON_NAME, 
        ADD_ON_INSTANCE_ID,
        MIN(ACTIVE_FROM) as first_paid_start
    FROM add_on_periods
    WHERE PERIOD_PAYMENT_STATUS = 'paid'
    GROUP BY 1, 2, 3
)
SELECT 
    t.ADD_ON_NAME,
    t.KEY_COUNTRY,
    t.BUSINESS_TYPE,
    COUNT(t.ADD_ON_INSTANCE_ID) as total_trials,
    SUM(CASE WHEN p.first_paid_start IS NOT NULL AND julianday(p.first_paid_start) <= julianday(t.trial_end) + 30 THEN 1 ELSE 0 END) as converted_trials
FROM trial_users t
LEFT JOIN paid_users p 
    ON t.ADD_ON_INSTANCE_ID = p.ADD_ON_INSTANCE_ID
GROUP BY 1, 2, 3;
"""

queries['q_payment_failures'] = """
SELECT 
    COUNT(ADD_ON_PERIOD_PK) AS unpaid_periods_count,
    SUM(PRICE_USD) AS total_lost_payments_usd
FROM add_on_periods
WHERE PERIOD_PAYMENT_STATUS = 'unpaid';
"""

queries['q_retention'] = """
WITH latest_period_per_instance AS (
    SELECT 
        ADD_ON_INSTANCE_ID,
        ADD_ON_NAME,
        MAX(ACTIVE_TO) as last_active_to
    FROM add_on_periods
    GROUP BY 1, 2
),
churn_status AS (
    SELECT 
        ADD_ON_INSTANCE_ID,
        ADD_ON_NAME,
        last_active_to,
        CASE WHEN julianday(last_active_to) < julianday((SELECT MAX(CREATED_AT) FROM periods)) THEN 1 ELSE 0 END as is_churned
    FROM latest_period_per_instance
),
reactivations AS (
    -- A reactivation is when there is a gap of more than 7 days between two periods for the same instance
    SELECT 
        a.ADD_ON_INSTANCE_ID,
        a.ADD_ON_NAME,
        COUNT(*) as reactivation_count
    FROM add_on_periods a
    JOIN add_on_periods b 
      ON a.ADD_ON_INSTANCE_ID = b.ADD_ON_INSTANCE_ID
      AND date(b.ACTIVE_FROM) > date(a.ACTIVE_TO)
      AND julianday(b.ACTIVE_FROM) - julianday(a.ACTIVE_TO) > 7
    GROUP BY 1, 2
)
SELECT 
    c.ADD_ON_NAME,
    COUNT(c.ADD_ON_INSTANCE_ID) as total_instances,
    SUM(c.is_churned) as churned_instances,
    SUM(CASE WHEN r.reactivation_count > 0 THEN 1 ELSE 0 END) as reactivated_instances
FROM churn_status c
LEFT JOIN reactivations r ON c.ADD_ON_INSTANCE_ID = r.ADD_ON_INSTANCE_ID
GROUP BY 1;
"""

queries['q_revenues'] = """
SELECT 
    REVENUE_MONTH,
    SUM(REVENUE_VALUE) as total_revenue
FROM monthly_add_on_revenue
GROUP BY REVENUE_MONTH
ORDER BY REVENUE_MONTH;
"""

print("Executing setup queries...")
conn.execute(queries['add_on_periods'])
conn.execute(queries['monthly_add_on_revenue'])

print("\n--- Free Trial Conversion ---")
df_conv = pd.read_sql(queries['q_free_trial_conversion'], conn)
print("Total trials:", df_conv['total_trials'].sum(), "Converted:", df_conv['converted_trials'].sum())

print("\n--- Payment Failures ---")
df_fail = pd.read_sql(queries['q_payment_failures'], conn)
print(df_fail)

print("\n--- Retention ---")
df_ret = pd.read_sql(queries['q_retention'], conn)
print(df_ret)

print("\n--- Revenues ---")
df_rev = pd.read_sql(queries['q_revenues'], conn)
print(df_rev.head())

conn.close()
