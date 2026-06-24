"""
Migration script: rewrites fresha_analysis.ipynb to use DuckDB instead of SQLite.
Run this once from the project root:
    python migrate_to_duckdb.py
"""
import json, re, copy, sys

NOTEBOOK_PATH = "fresha_analysis.ipynb"

# ─── Text-level replacements (applied line-by-line) ────────────────────────
REPLACEMENTS = [
    # imports / connection
    (r"import sqlite3\n",                 "import duckdb\n"),
    # helper – pd.read_sql → duckdb execute + lowercase columns
    (r"return pd\.read_sql\(query, connection\)\.rename\(columns=str\.lower\)",
     "df = connection.execute(query).df()\n"
     "    df.columns = df.columns.str.lower()\n"
     "    return df"),
    # comment update
    (r"# Helper: normalise column names returned by SQLite to lowercase\n",
     "# Helper: run SQL via DuckDB and return a DataFrame with lowercase column names\n"),
    # view registration: TEMPORARY VIEW → OR REPLACE VIEW
    (r"CREATE TEMPORARY VIEW\b",          "CREATE OR REPLACE VIEW"),
    # date arithmetic: julianday difference → datediff / direct subtraction
    (r"julianday\(p\.first_paid_start\)\s*<=\s*julianday\(t\.trial_end\)\s*\+\s*30",
     "p.first_paid_start::DATE <= t.trial_end::DATE + INTERVAL '30' DAY"),
    # retention: gap > 7 days between periods
    (r"julianday\(b\.active_from\)\s*-\s*julianday\(a\.active_to\)\s*>\s*7",
     "(b.active_from::DATE - a.active_to::DATE) > 7"),
    (r"AND date\(b\.active_from\)\s*>\s*date\(a\.active_to\)\n",
     "AND b.active_from::DATE > a.active_to::DATE\n"),
    # churn: last_active_to < max(period_created_at)
    (r"WHEN julianday\(last_active_to\)\s*<\n\s*julianday\(\(SELECT MAX\(period_created_at\) FROM stg_periods\)\)",
     "WHEN last_active_to::DATE <\n"
     "                 (SELECT MAX(period_created_at::DATE) FROM stg_periods)"),
    # SQLite strftime → DuckDB strftime (arg order: value first, then format)
    (r"strftime\('(%[YmdHMSfz%-]+)',\s*(\w+)\)",
     r"strftime(\2, '\1')"),
    # date() casts in calendar JOINs → ::DATE
    (r"date\(p\.active_from\)",           "p.active_from::DATE"),
    (r"date\(p\.active_to\)",             "p.active_to::DATE"),
    # int_periods_duration: julianday subtraction → datediff in days
    (r"CAST\(julianday\(active_to\)\s*-\s*julianday\(active_from\)\s*AS REAL\)",
     "datediff('day', active_from::DATE, active_to::DATE)::FLOAT"),
    # Boolean literal for is_trial_period
    (r"is_trial_period = 'True' OR is_trial_period = 1",
     "is_trial_period = TRUE OR is_trial_period = 'True'"),
    (r"IS_TRIAL_PERIOD = 'True' OR IS_TRIAL_PERIOD = 1",
     "IS_TRIAL_PERIOD = TRUE OR IS_TRIAL_PERIOD = 'True'"),
    # Markdown title update
    (r"dbt-like SQLite pipeline",         "dbt-like DuckDB pipeline"),
    (r"## 2\. SQLite Data Pipeline",      "## 2. DuckDB Data Pipeline"),
    # Ingest cell comment
    (r"# Ingest CSVs into in-memory SQLite\n",
     "# Ingest CSVs into in-memory DuckDB\n"),
    (r"Raw tables loaded into SQLite",    "Raw tables loaded into DuckDB"),
]

# ─── Full cell replacements keyed on cell id ───────────────────────────────
FULL_CELL_REPLACEMENTS = {

    # Setup cell: replace sqlite3 import and connection; fix helper
    "cell-setup": [
        "import duckdb\n",
        "import pandas as pd\n",
        "import matplotlib.pyplot as plt\n",
        "import matplotlib.ticker as mticker\n",
        "import warnings\n",
        "warnings.filterwarnings('ignore')\n",
        "\n",
        "# ── Visual style ────────────────────────────────────────────────────────────\n",
        "plt.style.use('dark_background')\n",
        "PALETTE = ['#7C5CBF', '#E8506A', '#3EC9A7', '#F5A623', '#5BC0EB', '#C879FF']\n",
        "plt.rcParams.update({\n",
        "    'figure.facecolor': '#1A1A2E',\n",
        "    'axes.facecolor':   '#16213E',\n",
        "    'axes.edgecolor':   '#2A2A4A',\n",
        "    'axes.labelcolor':  '#C8C8E0',\n",
        "    'axes.titlesize':   13,\n",
        "    'axes.titleweight': 'bold',\n",
        "    'xtick.color':      '#9090B0',\n",
        "    'ytick.color':      '#9090B0',\n",
        "    'grid.color':       '#2A2A4A',\n",
        "    'grid.linestyle':   '--',\n",
        "    'text.color':       '#E0E0FF',\n",
        "    'font.family':      'sans-serif',\n",
        "})\n",
        "\n",
        "# Helper: run SQL via DuckDB and return a DataFrame with lowercase column names\n",
        "def sql(query, connection):\n",
        "    \"\"\"Run a SQL query and return a DataFrame with lowercase column names.\"\"\"\n",
        "    df = connection.execute(query).df()\n",
        "    df.columns = df.columns.str.lower()\n",
        "    return df\n",
        "\n",
        "DATA_DIR = 'data/'\n",
        "print('Setup complete')",
    ],

    # EDA load cell: use DuckDB read_csv_auto instead of pandas
    "cell-eda-load": [
        "# Load raw CSVs directly into DuckDB (no pandas round-trip needed)\n",
        "conn = duckdb.connect(':memory:')\n",
        "\n",
        "conn.execute(\"CREATE OR REPLACE VIEW calendar  AS SELECT * FROM read_csv_auto('data/calendar.csv')\")\n",
        "conn.execute(\"CREATE OR REPLACE VIEW instances AS SELECT * FROM read_csv_auto('data/instances.csv')\")\n",
        "conn.execute(\"CREATE OR REPLACE VIEW partners  AS SELECT * FROM read_csv_auto('data/partners.csv')\")\n",
        "conn.execute(\"CREATE OR REPLACE VIEW periods   AS SELECT * FROM read_csv_auto('data/periods.csv')\")\n",
        "\n",
        "tables = {'calendar': 'calendar', 'instances': 'instances', 'partners': 'partners', 'periods': 'periods'}\n",
        "for name, view in tables.items():\n",
        "    df_preview = conn.execute(f'SELECT * FROM {view}').df()\n",
        "    print(f\"\\n{'─'*60}\")\n",
        "    print(f\"  {name.upper()}  |  {df_preview.shape[0]:,} rows x {df_preview.shape[1]} cols\")\n",
        "    print(f\"{'─'*60}\")\n",
        "    display(df_preview.head(3))",
    ],

    # EDA plots cell: query via DuckDB instead of using pandas DataFrames
    "cell-eda-plots": [
        "instances_df = conn.execute('SELECT * FROM instances').df()\n",
        "periods_df   = conn.execute('SELECT * FROM periods').df()\n",
        "\n",
        "fig, axes = plt.subplots(1, 3, figsize=(16, 4))\n",
        "fig.suptitle('Key Distributions -- Source Data', fontsize=15, fontweight='bold', y=1.02)\n",
        "\n",
        "# Instances by add-on\n",
        "counts = instances_df['ADD_ON_NAME'].value_counts()\n",
        "axes[0].barh(counts.index, counts.values, color=PALETTE[:len(counts)])\n",
        "axes[0].set_title('Instances by Add-on')\n",
        "axes[0].set_xlabel('Count')\n",
        "\n",
        "# Payment status\n",
        "counts2 = periods_df['PERIOD_PAYMENT_STATUS'].value_counts()\n",
        "axes[1].bar(counts2.index, counts2.values, color=PALETTE[:len(counts2)])\n",
        "axes[1].set_title('Periods by Payment Status')\n",
        "axes[1].set_ylabel('Count')\n",
        "\n",
        "# Trial vs non-trial\n",
        "counts3 = periods_df['IS_TRIAL_PERIOD'].value_counts()\n",
        "axes[2].pie(\n",
        "    counts3.values, labels=[str(v) for v in counts3.index],\n",
        "    colors=PALETTE[:len(counts3)], autopct='%1.1f%%',\n",
        "    textprops={'color': '#E0E0FF'}, startangle=140\n",
        ")\n",
        "axes[2].set_title('Trial vs Non-Trial Periods')\n",
        "\n",
        "plt.tight_layout()\n",
        "plt.show()\n",
        "\n",
        "periods_df['ACTIVE_FROM'] = pd.to_datetime(periods_df['ACTIVE_FROM'])\n",
        "periods_df['ACTIVE_TO']   = pd.to_datetime(periods_df['ACTIVE_TO'])\n",
        "print(f\"\\nDate range: {periods_df['ACTIVE_FROM'].min().date()}  ->  {periods_df['ACTIVE_TO'].max().date()}\")\n",
        "print(f\"Payment statuses: {periods_df['PERIOD_PAYMENT_STATUS'].unique().tolist()}\")",
    ],

    # Ingest cell: remove -- it's now handled in cell-eda-load
    "cell-ingest": [
        "# Data already loaded via read_csv_auto in the EDA cell above.\n",
        "# This cell is kept as a placeholder for compatibility.\n",
        "print('DuckDB in-memory connection ready with raw CSV views.')",
    ],

    # Intermediate layer: replace SQLite-specific date functions
    "cell-intermediate": [
        "# -- INTERMEDIATE LAYER --\n",
        "\n",
        "conn.execute(\"\"\"\n",
        "CREATE OR REPLACE VIEW int_periods_duration AS\n",
        "SELECT\n",
        "    add_on_period_pk,\n",
        "    add_on_instance_id,\n",
        "    active_from,\n",
        "    active_to,\n",
        "    datediff('day', active_from::DATE, active_to::DATE)::FLOAT AS duration_days\n",
        "FROM stg_periods;\n",
        "\"\"\")\n",
        "\n",
        "conn.execute(\"\"\"\n",
        "CREATE OR REPLACE VIEW int_period_calendar_days AS\n",
        "SELECT\n",
        "    p.add_on_period_pk,\n",
        "    COUNT(c.calendar_date) AS total_days\n",
        "FROM stg_periods p\n",
        "JOIN stg_calendar c\n",
        "    ON  c.calendar_date >= p.active_from::DATE\n",
        "    AND c.calendar_date <= p.active_to::DATE\n",
        "GROUP BY p.add_on_period_pk;\n",
        "\"\"\")\n",
        "\n",
        "conn.execute(\"\"\"\n",
        "CREATE OR REPLACE VIEW int_daily_revenue AS\n",
        "SELECT\n",
        "    p.add_on_period_pk,\n",
        "    p.add_on_instance_id,\n",
        "    c.month                              AS revenue_month,\n",
        "    (p.price_usd * 1.0) / pd.total_days AS daily_revenue_value\n",
        "FROM stg_periods p\n",
        "JOIN int_period_calendar_days pd ON p.add_on_period_pk = pd.add_on_period_pk\n",
        "JOIN stg_calendar c\n",
        "    ON  c.calendar_date >= p.active_from::DATE\n",
        "    AND c.calendar_date <= p.active_to::DATE\n",
        "WHERE p.period_payment_status = 'paid';\n",
        "\"\"\")\n",
        "\n",
        "conn.execute(\"\"\"\n",
        "CREATE OR REPLACE VIEW int_monthly_revenue AS\n",
        "SELECT\n",
        "    add_on_period_pk,\n",
        "    add_on_instance_id,\n",
        "    revenue_month,\n",
        "    SUM(daily_revenue_value) AS revenue_value\n",
        "FROM int_daily_revenue\n",
        "GROUP BY 1, 2, 3;\n",
        "\"\"\")\n",
        "\n",
        "print('Intermediate views created')",
    ],

    # Retention query: replace SQLite julianday with DuckDB date arithmetic
    "cell-ret-query": [
        "df_ret = sql(\"\"\"\n",
        "WITH latest_period_per_instance AS (\n",
        "    SELECT add_on_instance_id, add_on_name, MAX(active_to) AS last_active_to\n",
        "    FROM fct_add_on_periods\n",
        "    GROUP BY 1, 2\n",
        "),\n",
        "churn_status AS (\n",
        "    SELECT\n",
        "        add_on_instance_id, add_on_name, last_active_to,\n",
        "        CASE\n",
        "            WHEN last_active_to::DATE <\n",
        "                 (SELECT MAX(period_created_at::DATE) FROM stg_periods)\n",
        "            THEN 1 ELSE 0\n",
        "        END AS is_churned\n",
        "    FROM latest_period_per_instance\n",
        "),\n",
        "reactivations AS (\n",
        "    -- Gap > 7 days between two periods for the same instance\n",
        "    SELECT a.add_on_instance_id, a.add_on_name, COUNT(*) AS reactivation_count\n",
        "    FROM fct_add_on_periods a\n",
        "    JOIN fct_add_on_periods b\n",
        "        ON  a.add_on_instance_id = b.add_on_instance_id\n",
        "        AND b.active_from::DATE > a.active_to::DATE\n",
        "        AND (b.active_from::DATE - a.active_to::DATE) > 7\n",
        "    GROUP BY 1, 2\n",
        ")\n",
        "SELECT\n",
        "    c.add_on_name,\n",
        "    COUNT(c.add_on_instance_id)                                                AS total_instances,\n",
        "    SUM(c.is_churned)                                                          AS churned_instances,\n",
        "    ROUND(CAST(SUM(c.is_churned) AS FLOAT) / COUNT(c.add_on_instance_id)*100, 2)\n",
        "                                                                               AS churn_rate_pct,\n",
        "    SUM(CASE WHEN r.reactivation_count > 0 THEN 1 ELSE 0 END)                 AS reactivated_instances\n",
        "FROM churn_status c\n",
        "LEFT JOIN reactivations r ON c.add_on_instance_id = r.add_on_instance_id\n",
        "GROUP BY 1\n",
        "ORDER BY churn_rate_pct DESC;\n",
        "\"\"\", conn)\n",
        "\n",
        "display(df_ret)",
    ],
}


def apply_replacements(lines):
    """Apply text-level replacements to a list of source lines."""
    result = []
    for line in lines:
        for old, new in REPLACEMENTS:
            line = re.sub(old, new, line)
        result.append(line)
    return result


def migrate_notebook(path):
    with open(path, "r", encoding="utf-8") as f:
        nb = json.load(f)

    new_cells = []
    for cell in nb["cells"]:
        cell = copy.deepcopy(cell)
        cell_id = cell.get("id", "")

        if cell["cell_type"] == "code":
            # Full replacement wins
            if cell_id in FULL_CELL_REPLACEMENTS:
                cell["source"] = FULL_CELL_REPLACEMENTS[cell_id]
            else:
                cell["source"] = apply_replacements(cell["source"])

            # Clear stale outputs
            cell["outputs"] = []
            cell["execution_count"] = None

        elif cell["cell_type"] == "markdown":
            cell["source"] = apply_replacements(cell["source"])

        new_cells.append(cell)

    nb["cells"] = new_cells

    out_path = path.replace(".ipynb", "_duckdb.ipynb")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(nb, f, ensure_ascii=False, indent=1)

    sys.stdout.buffer.write(b"Migration complete! Written to: " + out_path.encode() + b"\n")
    sys.stdout.buffer.write(b"Open it in Jupyter and run Kernel > Restart & Run All.\n")
    sys.stdout.buffer.write(b"Ensure duckdb is installed: pip install duckdb\n")


if __name__ == "__main__":
    migrate_notebook(NOTEBOOK_PATH)
