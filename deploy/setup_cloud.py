"""
Loads payroll_db into a cloud MySQL server (e.g. Railway) for the live demo.

It runs the same SQL files as ./setup.sh (01-06), then a cloud version of the
security step: roles are created as usual, but the only MySQL account is the
app account 'payroll_app'@'%' with a password YOU choose. The local demo
accounts (neha / rahul MySQL users) are NOT created online, because anyone on
the internet could try them.

Run from the project folder on your Mac:
    python3 deploy/setup_cloud.py
It asks for the cloud host, port and root password (from Railway's Variables
tab) and a new password for the app account, then prints the exact text to
paste into Streamlit Cloud -> App settings -> Secrets.

Re-running it rebuilds the database from scratch (resets the demo data).
Needs: the mysql command-line client (comes with Homebrew MySQL).
"""
import getpass
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ["01_schema", "02_functions", "03_views", "04_procedures", "05_triggers", "06_seed_data"]


def ask(prompt, env, default=None):
    if os.getenv(env):
        return os.environ[env]
    suffix = f" [{default}]" if default else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value or default


def ask_secret(prompt, env):
    if os.getenv(env) is not None:
        return os.environ[env]
    return getpass.getpass(f"{prompt}: ")


def run_sql(sql_text, host, port, user, password, label):
    result = subprocess.run(
        ["mysql", "--host", host, "--port", str(port), "--user", user, "--connect-timeout", "30"],
        input=sql_text, text=True, capture_output=True, env=dict(os.environ, MYSQL_PWD=password))
    if result.returncode != 0:
        sys.exit(f"\nFailed while running {label}:\n{result.stderr.strip()}")
    print(f"  ok  {label}")


def cloud_security_sql(app_password):
    """07_security.sql, minus the local demo users, plus a remote-capable app account."""
    text = (ROOT / "sql" / "07_security.sql").read_text()
    cut = text.index("-- Demo MySQL accounts")
    pw = app_password.replace("\\", "\\\\").replace("'", "''")
    return text[:cut] + f"""
-- Cloud deployment: only the application account, reachable from any host
DROP USER IF EXISTS 'payroll_app'@'%';
CREATE USER 'payroll_app'@'%' IDENTIFIED BY '{pw}';
GRANT 'payroll_app_role' TO 'payroll_app'@'%';
SET DEFAULT ROLE ALL TO 'payroll_app'@'%';
"""


def main():
    if not shutil.which("mysql"):
        sys.exit("The 'mysql' command was not found. Install it with:  brew install mysql")

    print("Cloud database details (Railway -> MySQL -> Variables / Connect tab)")
    host = ask("Public host (e.g. xxxx.proxy.rlwy.net)", "CLOUD_DB_HOST")
    port = int(ask("Public port", "CLOUD_DB_PORT"))
    user = ask("Admin user", "CLOUD_DB_USER", "root")
    password = ask_secret("Admin password (MYSQLPASSWORD) - hidden while typing", "CLOUD_DB_PASSWORD")

    app_pw = ask_secret("Choose a NEW password for the app account (min 8 chars) - hidden", "CLOUD_APP_PASSWORD")
    if len(app_pw) < 8:
        sys.exit("App password must be at least 8 characters.")
    if os.getenv("CLOUD_APP_PASSWORD") is None and getpass.getpass("Type it again: ") != app_pw:
        sys.exit("Passwords did not match.")

    print(f"\nBuilding payroll_db on {host}:{port} (this replaces any existing payroll_db)...")
    for f in FILES:
        run_sql((ROOT / "sql" / f"{f}.sql").read_text(), host, port, user, password, f"sql/{f}.sql")
    run_sql(cloud_security_sql(app_pw), host, port, user, password, "cloud security (roles + app account)")

    # quick check, connecting exactly the way the web app will
    try:
        import mysql.connector
        c = mysql.connector.connect(host=host, port=port, user="payroll_app", password=app_pw,
                                    database="payroll_db", connection_timeout=30)
        cur = c.cursor()
        cur.execute("SELECT COUNT(*) FROM employees")
        emps = cur.fetchone()[0]
        cur.execute("SELECT net_salary FROM v_salary_slip WHERE emp_id = 1004 AND pay_month = '2026-10-01'")
        rahul = cur.fetchone()[0]
        c.close()
        print(f"\nCheck passed: app account connects; {emps} employees; Rahul's October net salary = {rahul}")
    except Exception as e:  # noqa: BLE001
        sys.exit(f"\nDatabase loaded, but the app account could not connect: {e}")

    toml_pw = app_pw.replace("\\", "\\\\").replace('"', '\\"')
    print("\n" + "=" * 64)
    print("Paste this into Streamlit Cloud -> your app -> Settings -> Secrets:")
    print("=" * 64)
    print(f"""[mysql]
host = "{host}"
port = {port}
user = "payroll_app"
password = "{toml_pw}"
database = "payroll_db"
""")
    print("Keep this private: never commit it to GitHub.")


if __name__ == "__main__":
    main()
