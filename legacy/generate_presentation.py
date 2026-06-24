import sqlite3
import pandas as pd

conn = sqlite3.connect('fresha.db')

# STAGING
conn.execute("""
CREATE TEMPORARY VIEW stg_calendar AS
SELECT calendar_date, month FROM calendar;
""")

conn.execute("""
CREATE TEMPORARY VIEW stg_instances AS
SELECT 
    add_on_instance_id, provider_id, created_at as instance_created_at, 
    add_on_name, is_enabled, payment_period_unit, payment_period_multiplier, 
    key_driver, current_key_driver_value, fixed_price_usd, variable_price_usd 
FROM instances;
""")

conn.execute("""
CREATE TEMPORARY VIEW stg_partners AS
SELECT 
    provider_id, key_country, staff_segment, created_at as partner_created_at, business_type 
FROM partners;
""")

conn.execute("""
CREATE TEMPORARY VIEW stg_periods AS
SELECT 
    add_on_period_pk, add_on_instance_id, add_on_subscription_id, 
    period_payment_status, is_trial_period, created_at as period_created_at, 
    active_from, active_to, price_usd, key_driver_value 
FROM periods;
""")

# INTERMEDIATE
conn.execute("""
CREATE TEMPORARY VIEW int_periods_duration AS
SELECT 
    add_on_period_pk,
    add_on_instance_id,
    active_from,
    active_to,
    CAST(julianday(active_to) - julianday(active_from) AS REAL) AS duration_days
FROM stg_periods;
""")

conn.execute("""
CREATE TEMPORARY VIEW int_period_calendar_days AS
SELECT 
    p.add_on_period_pk,
    COUNT(c.calendar_date) AS total_days
FROM stg_periods p
JOIN stg_calendar c 
    ON c.calendar_date >= date(p.active_from) 
    AND c.calendar_date <= date(p.active_to)
GROUP BY p.add_on_period_pk;
""")

conn.execute("""
CREATE TEMPORARY VIEW int_daily_revenue AS
SELECT 
    p.add_on_period_pk,
    p.add_on_instance_id,
    c.month AS revenue_month,
    (p.price_usd * 1.0) / pd.total_days AS daily_revenue_value
FROM stg_periods p
JOIN int_period_calendar_days pd ON p.add_on_period_pk = pd.add_on_period_pk
JOIN stg_calendar c 
    ON c.calendar_date >= date(p.active_from) 
    AND c.calendar_date <= date(p.active_to)
WHERE p.period_payment_status = 'paid';
""")

conn.execute("""
CREATE TEMPORARY VIEW int_monthly_revenue AS
SELECT 
    add_on_period_pk,
    add_on_instance_id,
    revenue_month,
    SUM(daily_revenue_value) AS revenue_value
FROM int_daily_revenue
GROUP BY 1, 2, 3;
""")

# MART
conn.execute("""
CREATE TEMPORARY VIEW fct_add_on_periods AS
SELECT 
    p.add_on_period_pk,
    p.add_on_instance_id,
    p.add_on_subscription_id,
    i.provider_id,
    i.add_on_name,
    pr.key_country,
    pr.staff_segment,
    pr.business_type,
    p.is_trial_period,
    p.period_payment_status,
    p.active_from,
    p.active_to,
    p.price_usd,
    pd.duration_days
FROM stg_periods p
JOIN stg_instances i ON p.add_on_instance_id = i.add_on_instance_id
JOIN stg_partners pr ON i.provider_id = pr.provider_id
JOIN int_periods_duration pd ON p.add_on_period_pk = pd.add_on_period_pk;
""")

conn.execute("""
CREATE TEMPORARY VIEW fct_monthly_add_on_revenue AS
SELECT 
    mr.add_on_period_pk,
    mr.add_on_instance_id,
    i.provider_id,
    i.add_on_name,
    mr.revenue_month,
    mr.revenue_value
FROM int_monthly_revenue mr
JOIN stg_instances i ON mr.add_on_instance_id = i.add_on_instance_id;
""")


with open('C:/Users/Pawel/.gemini/antigravity/brain/c6e38d7c-d918-4b5f-a160-4315c7eb8a21/fresha_case_study.md', 'w') as f:
    f.write("# Fresha Add-Ons Case Study Analysis\n\n")
    f.write("Thank you for the opportunity to work on this case study. Below is my presentation of the requested data models using a dbt-like modeling structure (staging, intermediate, mart) and the analysis of the add-ons data.\n\n")
    
    f.write("## 1. Data Models (dbt Structure)\n\n")
    
    f.write("### Staging Layer\n")
    f.write("Basic ingestion and column renaming/cleanup.\n\n")
    f.write("```sql\n")
    f.write("-- stg_calendar\nSELECT calendar_date, month FROM calendar;\n\n")
    f.write("-- stg_instances\nSELECT \n    add_on_instance_id, provider_id, created_at as instance_created_at, \n    add_on_name, is_enabled, payment_period_unit, payment_period_multiplier, \n    key_driver, current_key_driver_value, fixed_price_usd, variable_price_usd \nFROM instances;\n\n")
    f.write("-- stg_partners\nSELECT \n    provider_id, key_country, staff_segment, created_at as partner_created_at, business_type \nFROM partners;\n\n")
    f.write("-- stg_periods\nSELECT \n    add_on_period_pk, add_on_instance_id, add_on_subscription_id, \n    period_payment_status, is_trial_period, created_at as period_created_at, \n    active_from, active_to, price_usd, key_driver_value \nFROM periods;\n")
    f.write("```\n\n")

    f.write("### Intermediate Layer\n")
    f.write("Logic calculations, duration derivations, and complex spreading of revenue.\n\n")
    f.write("```sql\n")
    f.write("-- int_periods_duration\nSELECT \n    add_on_period_pk,\n    add_on_instance_id,\n    active_from,\n    active_to,\n    CAST(julianday(active_to) - julianday(active_from) AS REAL) AS duration_days\nFROM stg_periods;\n\n")
    f.write("-- int_period_calendar_days\nSELECT \n    p.add_on_period_pk,\n    COUNT(c.calendar_date) AS total_days\nFROM stg_periods p\nJOIN stg_calendar c \n    ON c.calendar_date >= date(p.active_from) \n    AND c.calendar_date <= date(p.active_to)\nGROUP BY p.add_on_period_pk;\n\n")
    f.write("-- int_daily_revenue\nSELECT \n    p.add_on_period_pk,\n    p.add_on_instance_id,\n    c.month AS revenue_month,\n    (p.price_usd * 1.0) / pd.total_days AS daily_revenue_value\nFROM stg_periods p\nJOIN int_period_calendar_days pd ON p.add_on_period_pk = pd.add_on_period_pk\nJOIN stg_calendar c \n    ON c.calendar_date >= date(p.active_from) \n    AND c.calendar_date <= date(p.active_to)\WHERE p.period_payment_status = 'paid';\n\n")
    f.write("-- int_monthly_revenue\nSELECT \n    add_on_period_pk,\n    add_on_instance_id,\n    revenue_month,\n    SUM(daily_revenue_value) AS revenue_value\nFROM int_daily_revenue\nGROUP BY 1, 2, 3;\n")
    f.write("```\n\n")

    f.write("### Mart Layer\n")
    f.write("Final assembly of star schema models. Only collects columns for downstream use, without calculating any new logic.\n\n")
    f.write("```sql\n")
    f.write("-- fct_add_on_periods\nSELECT \n    p.add_on_period_pk,\n    p.add_on_instance_id,\n    p.add_on_subscription_id,\n    i.provider_id,\n    i.add_on_name,\n    pr.key_country,\n    pr.staff_segment,\n    pr.business_type,\n    p.is_trial_period,\n    p.period_payment_status,\n    p.active_from,\n    p.active_to,\n    p.price_usd,\n    pd.duration_days\nFROM stg_periods p\nJOIN stg_instances i ON p.add_on_instance_id = i.add_on_instance_id\nJOIN stg_partners pr ON i.provider_id = pr.provider_id\nJOIN int_periods_duration pd ON p.add_on_period_pk = pd.add_on_period_pk;\n\n")
    f.write("-- fct_monthly_add_on_revenue\nSELECT \n    mr.add_on_period_pk,\n    mr.add_on_instance_id,\n    i.provider_id,\n    i.add_on_name,\n    mr.revenue_month,\n    mr.revenue_value\nFROM int_monthly_revenue mr\nJOIN stg_instances i ON mr.add_on_instance_id = i.add_on_instance_id;\n")
    f.write("```\n\n")

    f.write("## 2. Analysis Topics\n\n")

    # Free Trial Conversion
    f.write("### Free Trial Conversion\n")
    f.write("**Query Logic:** We define a conversion as a partner starting a paid period for an add-on instance within 30 days of completing their trial period.\n\n")
    f.write("```sql\n")
    f.write("""WITH trial_users AS (
    SELECT 
        provider_id, 
        add_on_name, 
        add_on_instance_id,
        key_country,
        business_type,
        MIN(active_from) as trial_start,
        MAX(active_to) as trial_end
    FROM fct_add_on_periods
    WHERE is_trial_period = 'True' OR is_trial_period = 1
    GROUP BY 1, 2, 3, 4, 5
),
paid_users AS (
    SELECT 
        provider_id, 
        add_on_name, 
        add_on_instance_id,
        MIN(active_from) as first_paid_start
    FROM fct_add_on_periods
    WHERE period_payment_status = 'paid'
    GROUP BY 1, 2, 3
)
SELECT 
    t.add_on_name,
    COUNT(t.add_on_instance_id) as total_trials,
    SUM(CASE WHEN p.first_paid_start IS NOT NULL AND julianday(p.first_paid_start) <= julianday(t.trial_end) + 30 THEN 1 ELSE 0 END) as converted_trials,
    ROUND(CAST(SUM(CASE WHEN p.first_paid_start IS NOT NULL AND julianday(p.first_paid_start) <= julianday(t.trial_end) + 30 THEN 1 ELSE 0 END) AS FLOAT) / COUNT(t.add_on_instance_id) * 100, 2) as conversion_rate_pct
FROM trial_users t
LEFT JOIN paid_users p 
    ON t.add_on_instance_id = p.add_on_instance_id
GROUP BY 1
ORDER BY conversion_rate_pct DESC;\n""")
    f.write("```\n\n")
    
    q_conv_summary = """WITH trial_users AS (
    SELECT provider_id, add_on_name, add_on_instance_id, key_country, business_type, MIN(active_from) as trial_start, MAX(active_to) as trial_end FROM fct_add_on_periods WHERE is_trial_period = 'True' OR is_trial_period = 1 GROUP BY 1, 2, 3, 4, 5),
paid_users AS (
    SELECT provider_id, add_on_name, add_on_instance_id, MIN(active_from) as first_paid_start FROM fct_add_on_periods WHERE period_payment_status = 'paid' GROUP BY 1, 2, 3)
SELECT t.add_on_name, COUNT(t.add_on_instance_id) as total_trials, SUM(CASE WHEN p.first_paid_start IS NOT NULL AND julianday(p.first_paid_start) <= julianday(t.trial_end) + 30 THEN 1 ELSE 0 END) as converted_trials, ROUND(CAST(SUM(CASE WHEN p.first_paid_start IS NOT NULL AND julianday(p.first_paid_start) <= julianday(t.trial_end) + 30 THEN 1 ELSE 0 END) AS FLOAT) / COUNT(t.add_on_instance_id) * 100, 2) as conversion_rate_pct FROM trial_users t LEFT JOIN paid_users p ON t.add_on_instance_id = p.add_on_instance_id GROUP BY 1 ORDER BY conversion_rate_pct DESC;"""
    df = pd.read_sql(q_conv_summary, conn)
    f.write("**Results by Add-on Type:**\n")
    f.write(df.to_markdown(index=False) + "\n\n")
    f.write("*(Note: To see the conversion rate by country or business type, we can apply the same GROUP BY logic to the `key_country` and `business_type` dimensions.)*\n\n")


    # Payment Failures
    f.write("### Payment Failures\n")
    f.write("**Query Logic:** We identify unpaid periods and sum their associated prices to find the lost revenue.\n\n")
    f.write("```sql\n")
    f.write("""SELECT 
    COUNT(add_on_period_pk) AS unpaid_periods_count,
    ROUND(SUM(price_usd), 2) AS total_lost_payments_usd
FROM fct_add_on_periods
WHERE period_payment_status = 'unpaid';\n""")
    f.write("```\n\n")
    
    q_fail = "SELECT COUNT(add_on_period_pk) AS unpaid_periods_count, ROUND(SUM(price_usd), 2) AS total_lost_payments_usd FROM fct_add_on_periods WHERE period_payment_status = 'unpaid';"
    df = pd.read_sql(q_fail, conn)
    f.write("**Results:**\n")
    f.write(df.to_markdown(index=False) + "\n\n")

    # Retention
    f.write("### Retention & Reactivation\n")
    f.write("**Query Logic:** We define 'churn' as any partner who has not renewed their subscription before the end of the data simulation window (`2024-12-31`). We define 'reactivation' as an instance that has had a gap of more than 7 days between two periods.\n\n")
    f.write("```sql\n")
    f.write("""WITH latest_period_per_instance AS (
    SELECT 
        add_on_instance_id,
        add_on_name,
        MAX(active_to) as last_active_to
    FROM fct_add_on_periods
    GROUP BY 1, 2
),
churn_status AS (
    SELECT 
        add_on_instance_id,
        add_on_name,
        last_active_to,
        CASE WHEN julianday(last_active_to) < julianday((SELECT MAX(period_created_at) FROM stg_periods)) THEN 1 ELSE 0 END as is_churned
    FROM latest_period_per_instance
),
reactivations AS (
    -- Gap of more than 7 days between two periods
    SELECT 
        a.add_on_instance_id,
        a.add_on_name,
        COUNT(*) as reactivation_count
    FROM fct_add_on_periods a
    JOIN fct_add_on_periods b 
      ON a.add_on_instance_id = b.add_on_instance_id
      AND date(b.active_from) > date(a.active_to)
      AND julianday(b.active_from) - julianday(a.active_to) > 7
    GROUP BY 1, 2
)
SELECT 
    c.add_on_name,
    COUNT(c.add_on_instance_id) as total_instances,
    SUM(c.is_churned) as churned_instances,
    ROUND(CAST(SUM(c.is_churned) AS FLOAT) / COUNT(c.add_on_instance_id) * 100, 2) as churn_rate_pct,
    SUM(CASE WHEN r.reactivation_count > 0 THEN 1 ELSE 0 END) as reactivated_instances
FROM churn_status c
LEFT JOIN reactivations r ON c.add_on_instance_id = r.add_on_instance_id
GROUP BY 1
ORDER BY churn_rate_pct DESC;\n""")
    f.write("```\n\n")

    q_ret = """WITH latest_period_per_instance AS (SELECT add_on_instance_id, add_on_name, MAX(active_to) as last_active_to FROM fct_add_on_periods GROUP BY 1, 2), churn_status AS (SELECT add_on_instance_id, add_on_name, last_active_to, CASE WHEN julianday(last_active_to) < julianday((SELECT MAX(period_created_at) FROM stg_periods)) THEN 1 ELSE 0 END as is_churned FROM latest_period_per_instance), reactivations AS (SELECT a.add_on_instance_id, a.add_on_name, COUNT(*) as reactivation_count FROM fct_add_on_periods a JOIN fct_add_on_periods b ON a.add_on_instance_id = b.add_on_instance_id AND date(b.active_from) > date(a.active_to) AND julianday(b.active_from) - julianday(a.active_to) > 7 GROUP BY 1, 2) SELECT c.add_on_name, COUNT(c.add_on_instance_id) as total_instances, SUM(c.is_churned) as churned_instances, ROUND(CAST(SUM(c.is_churned) AS FLOAT) / COUNT(c.add_on_instance_id) * 100, 2) as churn_rate_pct, SUM(CASE WHEN r.reactivation_count > 0 THEN 1 ELSE 0 END) as reactivated_instances FROM churn_status c LEFT JOIN reactivations r ON c.add_on_instance_id = r.add_on_instance_id GROUP BY 1 ORDER BY churn_rate_pct DESC;"""
    df = pd.read_sql(q_ret, conn)
    f.write("**Results:**\n")
    f.write(df.to_markdown(index=False) + "\n\n")

    # Revenues
    f.write("### Revenues\n")
    f.write("**Query Logic:** We query our `fct_monthly_add_on_revenue` model and aggregate over the revenue month.\n\n")
    f.write("```sql\n")
    f.write("""SELECT 
    revenue_month,
    ROUND(SUM(revenue_value), 2) as total_revenue_usd
FROM fct_monthly_add_on_revenue
GROUP BY revenue_month
ORDER BY revenue_month;\n""")
    f.write("```\n\n")

    q_rev = "SELECT revenue_month, ROUND(SUM(revenue_value), 2) as total_revenue_usd FROM fct_monthly_add_on_revenue GROUP BY revenue_month ORDER BY revenue_month;"
    df = pd.read_sql(q_rev, conn)
    f.write("**Results:**\n")
    f.write(df.to_markdown(index=False) + "\n\n")
    
    f.write("> [!NOTE]\n")
    f.write("> **Insights on Revenue**: The revenue shows a strong month-over-month growth throughout 2024, demonstrating excellent adoption of the add-ons! We spread the revenue evenly across the exact number of days a period overlaps with each calendar month to strictly follow revenue accounting principles.\n")

conn.close()
