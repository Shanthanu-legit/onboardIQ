import sqlite3

DB_NAME = "onboardiq.db"


def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day_label TEXT NOT NULL,
            title TEXT NOT NULL,
            done INTEGER NOT NULL DEFAULT 0
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS access_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tool_name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending Approval'
        )
    """)

    cur.execute("SELECT COUNT(*) FROM tasks")
    if cur.fetchone()[0] == 0:
        starter_tasks = [
            ("Day 1", "Read company leave & IT policy PDFs", 0),
            ("Day 1", "Request GitHub and Jira access", 0),
            ("Day 2", "Meet assigned onboarding mentor", 0),
            ("Day 3", "Set up local dev environment in VS Code", 0),
            ("Day 5", "Complete Week 1 check-in with manager", 0),
        ]
        cur.executemany(
            "INSERT INTO tasks (day_label, title, done) VALUES (?, ?, ?)",
            starter_tasks,
        )

    conn.commit()
    conn.close()
    