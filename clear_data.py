"""
clear_data.py — Wipes ALL data from the database for a fresh start.
Run this if you want to clear demo/test data and start tracking for real.

Usage:
    python clear_data.py
"""

import sqlite3
import os

DB_PATH     = "study_tracker.db"
STATUS_FILE = "tracker_status.json"

print("⚠️  This will DELETE all session and summary data from the database.")
confirm = input("    Type  YES  to confirm: ").strip()

if confirm != "YES":
    print("Cancelled. Nothing was deleted.")
    exit()

# Clear database tables
conn = sqlite3.connect(DB_PATH)
conn.execute("DELETE FROM app_sessions")
conn.execute("DELETE FROM daily_summary")
conn.execute("DELETE FROM sqlite_sequence WHERE name='app_sessions'")
conn.execute("DELETE FROM sqlite_sequence WHERE name='daily_summary'")
conn.commit()
conn.close()

# Clear the live status file too
if os.path.exists(STATUS_FILE):
    os.remove(STATUS_FILE)

print("\n✅ Database cleared! All demo data removed.")
print("   Start the tracker fresh with:  python tracker.py")
print("   Then open the dashboard:       streamlit run app.py")