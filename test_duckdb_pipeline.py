"""Smoke-test: verifies the full DuckDB SQL pipeline runs correctly."""
import duckdb

conn = duckdb.connect(':memory:')

# ── Load CSVs ───────────────────────────────────────────────────────────────
conn.execute("CREATE OR REPLACE VIEW calendar  AS SELECT * FROM read_csv_auto('data/calendar.csv')")
conn.execute("CREATE OR REPLACE VIEW instances AS SELECT * FROM read_csv_auto('data/instances.csv')")
conn.execute("CREATE OR REPLACE VIEW partners  AS SELECT * FROM read_csv_auto('data/partners.csv')")
conn.execute("CREATE OR REPLACE VIEW periods   AS SELECT * FROM read_csv_auto('data/periods.csv')")

for tbl in ['calendar', 'instances', 'partners', 'periods']:
    n = conn.execute(f'SELECT COUNT(*) FROM {tbl}').fetchone()[0]
    print(f'{tbl}: {n} rows')

# ── Staging ─────────────────────────────────────────────────────────────────
conn.execute("""
CREATE OR REPLACE VIEW stg_calendar AS
SELECT CALENDAR_DATE AS calendar_date, MONTH AS month FROM calendar
""")
conn.execute("""
CREATE OR REPLACE VIEW stg_instances AS
SELECT ADD_ON_INSTANCE_ID AS add_on_instance_id, PROVIDER_ID AS provider_id,
    CREATED_AT AS instance_created_at, ADD_ON_NAME AS add_on_name, IS_ENABLED AS is_enabled,
    PAYMENT_PERIOD_UNIT AS payment_period_unit, PAYMENT_PERIOD_MULTIPLIER AS payment_period_multiplier,
    KEY_DRIVER AS key_driver, CURRENT_KEY_DRIVER_VALUE AS current_key_driver_value,
    FIXED_PRICE_USD AS fixed_price_usd, VARIABLE_PRICE_USD AS variable_price_usd
FROM instances
""")
conn.execute("""
CREATE OR REPLACE VIEW stg_partners AS
SELECT PROVIDER_ID AS provider_id, KEY_COUNTRY AS key_country, STAFF_SEGMENT AS staff_segment,
    CREATED_AT AS partner_created_at, BUSINESS_TYPE AS business_type
FROM partners
""")
conn.execute("""
CREATE OR REPLACE VIEW stg_periods AS
SELECT ADD_ON_PERIOD_PK AS add_on_period_pk, ADD_ON_INSTANCE_ID AS add_on_instance_id,
    ADD_ON_SUBSCRIPTION_ID AS add_on_subscription_id, PERIOD_PAYMENT_STATUS AS period_payment_status,
    IS_TRIAL_PERIOD AS is_trial_period, CREATED_AT AS period_created_at,
    ACTIVE_FROM AS active_from, ACTIVE_TO AS active_to,
    PRICE_USD AS price_usd, KEY_DRIVER_VALUE AS key_driver_value
FROM periods
""")
print('Staging views OK')

# ── Intermediate ─────────────────────────────────────────────────────────────
conn.execute("""
CREATE OR REPLACE VIEW int_periods_duration AS
SELECT add_on_period_pk, add_on_instance_id, active_from, active_to,
    datediff('day', active_from::DATE, active_to::DATE)::FLOAT AS duration_days
FROM stg_periods
""")

conn.execute("""
CREATE OR REPLACE VIEW int_period_calendar_days AS
SELECT p.add_on_period_pk, COUNT(c.calendar_date) AS total_days
FROM stg_periods p
JOIN stg_calendar c
    ON  c.calendar_date >= p.active_from::DATE
    AND c.calendar_date <= p.active_to::DATE
GROUP BY p.add_on_period_pk
""")

conn.execute("""
CREATE OR REPLACE VIEW int_daily_revenue AS
SELECT p.add_on_period_pk, p.add_on_instance_id, c.month AS revenue_month,
    (p.price_usd * 1.0) / pd.total_days AS daily_revenue_value
FROM stg_periods p
JOIN int_period_calendar_days pd ON p.add_on_period_pk = pd.add_on_period_pk
JOIN stg_calendar c
    ON  c.calendar_date >= p.active_from::DATE
    AND c.calendar_date <= p.active_to::DATE
WHERE p.period_payment_status = 'paid'
""")

conn.execute("""
CREATE OR REPLACE VIEW int_monthly_revenue AS
SELECT add_on_period_pk, add_on_instance_id, revenue_month, SUM(daily_revenue_value) AS revenue_value
FROM int_daily_revenue GROUP BY 1, 2, 3
""")
print('Intermediate views OK')

# ── Mart ─────────────────────────────────────────────────────────────────────
conn.execute("""
CREATE OR REPLACE VIEW fct_add_on_periods AS
SELECT p.add_on_period_pk, p.add_on_instance_id, p.add_on_subscription_id,
    i.provider_id, i.add_on_name, pr.key_country, pr.staff_segment, pr.business_type,
    p.is_trial_period, p.period_payment_status, p.active_from, p.active_to,
    p.price_usd, pd.duration_days
FROM stg_periods p
JOIN stg_instances i ON p.add_on_instance_id = i.add_on_instance_id
JOIN stg_partners pr ON i.provider_id = pr.provider_id
JOIN int_periods_duration pd ON p.add_on_period_pk = pd.add_on_period_pk
""")

conn.execute("""
CREATE OR REPLACE VIEW fct_monthly_add_on_revenue AS
SELECT mr.add_on_period_pk, mr.add_on_instance_id, i.provider_id, i.add_on_name,
    mr.revenue_month, mr.revenue_value
FROM int_monthly_revenue mr
JOIN stg_instances i ON mr.add_on_instance_id = i.add_on_instance_id
""")

n_p = conn.execute('SELECT COUNT(*) FROM fct_add_on_periods').fetchone()[0]
n_r = conn.execute('SELECT COUNT(*) FROM fct_monthly_add_on_revenue').fetchone()[0]
print(f'fct_add_on_periods: {n_p} rows')
print(f'fct_monthly_add_on_revenue: {n_r} rows')

# ── Business queries ──────────────────────────────────────────────────────────
df_conv = conn.execute("""
WITH trial_users AS (
    SELECT provider_id, add_on_name, add_on_instance_id, key_country, business_type,
        MIN(active_from) AS trial_start, MAX(active_to) AS trial_end
    FROM fct_add_on_periods
    WHERE is_trial_period = TRUE OR is_trial_period = 'True'
    GROUP BY 1, 2, 3, 4, 5
),
paid_users AS (
    SELECT provider_id, add_on_name, add_on_instance_id, MIN(active_from) AS first_paid_start
    FROM fct_add_on_periods WHERE period_payment_status = 'paid' GROUP BY 1, 2, 3
)
SELECT t.add_on_name,
    COUNT(t.add_on_instance_id) AS total_trials,
    SUM(CASE WHEN p.first_paid_start IS NOT NULL
              AND p.first_paid_start::DATE <= t.trial_end::DATE + INTERVAL '30' DAY
             THEN 1 ELSE 0 END) AS converted_trials,
    ROUND(
        CAST(SUM(CASE WHEN p.first_paid_start IS NOT NULL
                       AND p.first_paid_start::DATE <= t.trial_end::DATE + INTERVAL '30' DAY
                      THEN 1 ELSE 0 END) AS FLOAT)
        / COUNT(t.add_on_instance_id) * 100, 2
    ) AS conversion_rate_pct
FROM trial_users t LEFT JOIN paid_users p ON t.add_on_instance_id = p.add_on_instance_id
GROUP BY 1 ORDER BY conversion_rate_pct DESC
""").df()
print('Conversion query OK:')
print(df_conv.to_string())

df_fail = conn.execute("""
SELECT COUNT(add_on_period_pk) AS unpaid_periods_count,
    ROUND(SUM(price_usd), 2) AS total_lost_revenue_usd
FROM fct_add_on_periods WHERE period_payment_status = 'unpaid'
""").df()
print('Payment failures OK:')
print(df_fail.to_string())

# DuckDB strftime: strftime(value, format)
df_fm = conn.execute("""
SELECT strftime(active_from::DATE, '%Y-%m') AS month, COUNT(*) AS n
FROM fct_add_on_periods WHERE period_payment_status = 'unpaid'
GROUP BY 1 ORDER BY 1 LIMIT 3
""").df()
print('strftime OK:')
print(df_fm.to_string())

df_ret = conn.execute("""
WITH latest AS (
    SELECT add_on_instance_id, add_on_name, MAX(active_to) AS last_active_to
    FROM fct_add_on_periods GROUP BY 1, 2
),
churn AS (
    SELECT add_on_instance_id, add_on_name, last_active_to,
        CASE WHEN last_active_to::DATE < (SELECT MAX(period_created_at::DATE) FROM stg_periods)
             THEN 1 ELSE 0 END AS is_churned
    FROM latest
),
react AS (
    SELECT a.add_on_instance_id, a.add_on_name, COUNT(*) AS reactivation_count
    FROM fct_add_on_periods a
    JOIN fct_add_on_periods b
        ON  a.add_on_instance_id = b.add_on_instance_id
        AND b.active_from::DATE > a.active_to::DATE
        AND (b.active_from::DATE - a.active_to::DATE) > 7
    GROUP BY 1, 2
)
SELECT c.add_on_name,
    COUNT(c.add_on_instance_id) AS total_instances,
    SUM(c.is_churned) AS churned_instances,
    ROUND(CAST(SUM(c.is_churned) AS FLOAT) / COUNT(c.add_on_instance_id)*100, 2) AS churn_rate_pct,
    SUM(CASE WHEN r.reactivation_count > 0 THEN 1 ELSE 0 END) AS reactivated_instances
FROM churn c LEFT JOIN react r ON c.add_on_instance_id = r.add_on_instance_id
GROUP BY 1 ORDER BY churn_rate_pct DESC
""").df()
print('Retention OK:')
print(df_ret.to_string())

print()
print('ALL SQL QUERIES PASS! DuckDB migration verified.')
