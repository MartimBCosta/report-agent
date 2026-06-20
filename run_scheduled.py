from report_agent import run_report, send_report_email
from datetime import datetime, timedelta
import os
import glob

FOLDER = r"C:\Users\marti\OneDrive\Documents\ai-agents\report_agent"
RECIPIENTS = ["martimcosta2000@gmail.com", "martimbdcosta@gmail.com"]

def get_latest_excel(folder):
    files = glob.glob(os.path.join(folder, "*.xlsx"))
    if not files:
        raise FileNotFoundError(f"No Excel files found in {folder}")
    return max(files, key=os.path.getmtime)

def get_last_week():
    today = datetime.today()
    last_monday = today - timedelta(days=today.weekday() + 7)
    return last_monday.isocalendar()[1]

if __name__ == "__main__":
    try:
        week = get_last_week()
        filepath = get_latest_excel(FOLDER)
        print(f"Running report for week {week}...")
        print(f"Using file: {os.path.basename(filepath)}")
        html, narrative = run_report(filepath, week)
        send_report_email(html, week, RECIPIENTS)
        print("[✓ Done]")
    except Exception as e:
        print(f"[ERROR] {e}")
        raise