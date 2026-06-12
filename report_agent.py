import anthropic
import pandas as pd
import os
import sys
import base64
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding='utf-8')
load_dotenv()
client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

SCOPES = ['https://www.googleapis.com/auth/gmail.send']

def authenticate_gmail():
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
    return build('gmail', 'v1', credentials=creds)

def load_data(filepath):
    df = pd.read_excel(filepath)
    df = df.dropna(subset=['Store', 'Year', 'Week', 'Net Sales', 'Tickets'])
    df['Year'] = df['Year'].astype(int)
    df['Week'] = df['Week'].astype(int)
    df['Store'] = df['Store'].astype(int).astype(str)
    df['Net Sales'] = df['Net Sales'].astype(float)
    df['Tickets'] = df['Tickets'].astype(float)
    return df

def calculate_metrics(df, week, current_year=2026, previous_year=2025):
    current = df[(df['Year'] == current_year) & (df['Week'] == week)]
    previous = df[(df['Year'] == previous_year) & (df['Week'] == week)]
    
    def summarize(data):
        return {
            'net_sales': data['Net Sales'].sum(),
            'tickets': data['Tickets'].sum(),
            'check': data['Net Sales'].sum() / data['Tickets'].sum() if data['Tickets'].sum() > 0 else 0
        }
    
    cur = summarize(current)
    prev = summarize(previous)
    
    def pct_change(a, b):
        return ((a - b) / b * 100) if b > 0 else 0
    
    total = {
        'current': cur,
        'previous': prev,
        'sss': pct_change(cur['net_sales'], prev['net_sales']),
        'sst': pct_change(cur['tickets'], prev['tickets']),
        'ssc': pct_change(cur['check'], prev['check'])
    }
    
    stores = {}
    for store in df['Store'].unique():
        cur_store = current[current['Store'] == store]
        prev_store = previous[previous['Store'] == store]
        if len(cur_store) > 0 and len(prev_store) > 0:
            cs = summarize(cur_store)
            ps = summarize(prev_store)
            stores[store] = {
                'current': cs,
                'previous': ps,
                'sss': pct_change(cs['net_sales'], ps['net_sales']),
                'sst': pct_change(cs['tickets'], ps['tickets']),
                'ssc': pct_change(cs['check'], ps['check'])
            }
    
    modes = {}
    total_prev_sales = prev['net_sales']
    for mode in df['Service Mode'].dropna().unique():
        cur_mode = current[current['Service Mode'] == mode]
        prev_mode = previous[previous['Service Mode'] == mode]
        if len(cur_mode) > 0 and len(prev_mode) > 0:
            cm = summarize(cur_mode)
            pm = summarize(prev_mode)
            contribution = (cm['net_sales'] - pm['net_sales']) / total_prev_sales * 100 if total_prev_sales > 0 else 0
            modes[mode] = {
                'current': cm,
                'previous': pm,
                'sss': pct_change(cm['net_sales'], pm['net_sales']),
                'contribution': contribution
            }
    
    return total, stores, modes

def generate_narrative(report_text):
    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        system="""You are a commercial analyst writing a weekly performance report for a QSR chain.
Write a concise executive summary (max 150 words) based on the data provided.
Rules:
- Write like a human analyst, not like AI. No corporate buzzwords.
- No phrases like "replicable model", "structural concern", "actionable insights", "leverage", "deep dive"
- Use plain direct language
- Flag what needs attention clearly
- Use the actual numbers from the data
- Short sentences. No padding.
- Do not use dashes or special characters, use plain text only
- Do not include a header or title at the start, just start writing directly
- Use "service mode mix" not "mode mix" or "channel mix"
- Say "average check" not "check average"
- Write in short paragraphs with a blank line between each paragraph
- Maximum 3 paragraphs
- SSS%, SST%, SSC% compare current year vs same week last year, always say "year over year" not "week over week" """,
        messages=[
            {
                "role": "user",
                "content": f"Write an executive summary for this weekly report:\n\n{report_text}"
            }
        ]
    )
    return message.content[0].text

def color_for(value):
    if value > 0.05:
        return "#2e7d32"
    elif value < -0.05:
        return "#c62828"
    return "#555555"

def fmt_pct(v):
    if abs(v) < 0.05:
        return "0.0%"
    if v < 0:
        return f"-&#8202;{abs(v):.1f}%"
    return f"+&#8202;{v:.1f}%"

def fmt_sales(v):
    return f"{v:,.0f}"

def kpi_label(label, value):
    return f"""<div style="font-size:14px;font-weight:bold;color:{color_for(value)};">
  {label}&#8202;: {fmt_pct(value)}
</div>"""

def build_html_email(week, total, stores, modes, narrative):
    store_rows = ""
    for store, data in sorted(stores.items()):
        store_rows += f"""
        <tr>
            <td style="padding:8px 12px;border-bottom:1px solid #eee;">Store {store}</td>
            <td style="padding:8px 12px;border-bottom:1px solid #eee;text-align:right;">{fmt_sales(data['current']['net_sales'])}</td>
            <td style="padding:8px 12px;border-bottom:1px solid #eee;text-align:right;color:{color_for(data['sss'])};font-weight:bold;">{fmt_pct(data['sss'])}</td>
            <td style="padding:8px 12px;border-bottom:1px solid #eee;text-align:right;color:{color_for(data['sst'])};font-weight:bold;">{fmt_pct(data['sst'])}</td>
            <td style="padding:8px 12px;border-bottom:1px solid #eee;text-align:right;color:{color_for(data['ssc'])};font-weight:bold;">{fmt_pct(data['ssc'])}</td>
        </tr>"""

    mode_rows = ""
    for mode, data in sorted(modes.items()):
        mode_rows += f"""
        <tr>
            <td style="padding:8px 12px;border-bottom:1px solid #eee;">{mode}</td>
            <td style="padding:8px 12px;border-bottom:1px solid #eee;text-align:right;">{fmt_sales(data['current']['net_sales'])}</td>
            <td style="padding:8px 12px;border-bottom:1px solid #eee;text-align:right;color:{color_for(data['sss'])};font-weight:bold;">{fmt_pct(data['sss'])}</td>
            <td style="padding:8px 12px;border-bottom:1px solid #eee;text-align:right;color:{color_for(data['contribution'])};font-weight:bold;">{fmt_pct(data['contribution'])} pp</td>
        </tr>"""

    best_store = max(stores.items(), key=lambda x: x[1]['sss'])
    worst_store = min(stores.items(), key=lambda x: x[1]['sss'])
    formatted_narrative = narrative.replace(chr(10) + chr(10), '<br><br>').replace(chr(10), '<br>')

    html = f"""
<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#f5f5f5;font-family:Arial,sans-serif;">
<div style="max-width:680px;margin:32px auto;background:#ffffff;border-radius:8px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,0.08);">

  <div style="background:#1a1a2e;padding:28px 32px;">
    <div style="color:#ffffff;font-size:20px;font-weight:bold;">Weekly Performance Report</div>
    <div style="color:#aaaacc;font-size:13px;margin-top:4px;">Week {week} - 2026 vs 2025</div>
  </div>

  <div style="padding:24px 32px;border-bottom:1px solid #eee;">
    <div style="font-size:13px;font-weight:600;text-transform:uppercase;color:#888;margin-bottom:16px;">Topline Results</div>
    <table width="100%" cellpadding="0" cellspacing="0">
      <tr>
        <td style="text-align:center;padding:12px;">
          <div style="font-size:11px;color:#888;text-transform:uppercase;">Net Sales</div>
          <div style="font-size:22px;font-weight:bold;color:#1a1a2e;">{fmt_sales(total['current']['net_sales'])}</div>
          {kpi_label('SSS', total['sss'])}
        </td>
        <td style="text-align:center;padding:12px;border-left:1px solid #eee;border-right:1px solid #eee;">
          <div style="font-size:11px;color:#888;text-transform:uppercase;">Tickets</div>
          <div style="font-size:22px;font-weight:bold;color:#1a1a2e;">{fmt_sales(total['current']['tickets'])}</div>
          {kpi_label('SST', total['sst'])}
        </td>
        <td style="text-align:center;padding:12px;">
          <div style="font-size:11px;color:#888;text-transform:uppercase;">Check</div>
          <div style="font-size:22px;font-weight:bold;color:#1a1a2e;">{total['current']['check']:.2f}</div>
          {kpi_label('SSC', total['ssc'])}
        </td>
      </tr>
    </table>
  </div>

  <div style="padding:24px 32px;border-bottom:1px solid #eee;background:#fafafa;">
    <div style="font-size:13px;font-weight:600;text-transform:uppercase;color:#888;margin-bottom:12px;">Executive Summary</div>
    <div style="font-size:14px;line-height:1.7;color:#333;">{formatted_narrative}</div>
  </div>

  <div style="padding:24px 32px;border-bottom:1px solid #eee;">
    <div style="font-size:13px;font-weight:600;text-transform:uppercase;color:#888;margin-bottom:16px;">By Store</div>
    <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
      <tr style="background:#f5f5f5;">
        <th style="padding:8px 12px;text-align:left;font-size:12px;color:#666;">Store</th>
        <th style="padding:8px 12px;text-align:right;font-size:12px;color:#666;">Net Sales</th>
        <th style="padding:8px 12px;text-align:right;font-size:12px;color:#666;">SSS%</th>
        <th style="padding:8px 12px;text-align:right;font-size:12px;color:#666;">SST%</th>
        <th style="padding:8px 12px;text-align:right;font-size:12px;color:#666;">SSC%</th>
      </tr>
      {store_rows}
    </table>
    <div style="margin-top:10px;font-size:12px;color:#666;">
      Best: <span style="color:#2e7d32;font-weight:bold;">Store {best_store[0]} ({fmt_pct(best_store[1]['sss'])})</span>
      &nbsp;&nbsp;Worst: <span style="color:#c62828;font-weight:bold;">Store {worst_store[0]} ({fmt_pct(worst_store[1]['sss'])})</span>
    </div>
  </div>

  <div style="padding:24px 32px;border-bottom:1px solid #eee;">
    <div style="font-size:13px;font-weight:600;text-transform:uppercase;color:#888;margin-bottom:16px;">By Service Mode</div>
    <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
      <tr style="background:#f5f5f5;">
        <th style="padding:8px 12px;text-align:left;font-size:12px;color:#666;">Channel</th>
        <th style="padding:8px 12px;text-align:right;font-size:12px;color:#666;">Net Sales</th>
        <th style="padding:8px 12px;text-align:right;font-size:12px;color:#666;">SSS%</th>
        <th style="padding:8px 12px;text-align:right;font-size:12px;color:#666;">Contribution</th>
      </tr>
      {mode_rows}
    </table>
  </div>

  <div style="padding:16px 32px;background:#f5f5f5;">
    <div style="font-size:11px;color:#aaa;text-align:center;">Performance Report</div>
  </div>

</div>
</body>
</html>"""
    return html

def send_report_email(html_content, week, recipients):
    service = authenticate_gmail()
    message = MIMEMultipart('alternative')
    message['to'] = ", ".join(recipients)
    message['subject'] = f"Week {week} Performance Report"
    message.attach(MIMEText(html_content, 'html'))
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    service.users().messages().send(userId='me', body={'raw': raw}).execute()
    print(f"[✓ Report emailed to {', '.join(recipients)}]")

def run_report(filepath, week):
    print(f"\nLoading data...")
    df = load_data(filepath)
    
    print(f"Calculating Week {week} metrics...")
    total, stores, modes = calculate_metrics(df, week)
    
    print("Generating executive summary...")
    
    report_text = f"""
Week {week}: Net Sales {total['current']['net_sales']:,.0f} vs {total['previous']['net_sales']:,.0f} | SSS: {total['sss']:+.1f}%
Tickets {total['current']['tickets']:,.0f} vs {total['previous']['tickets']:,.0f} | SST: {total['sst']:+.1f}%
Check {total['current']['check']:.2f} vs {total['previous']['check']:.2f} | SSC: {total['ssc']:+.1f}%
Stores: {', '.join([f"Store {s}: SSS {d['sss']:+.1f}% SST {d['sst']:+.1f}%" for s, d in stores.items()])}
Service modes: {', '.join([f"{m}: SSS {d['sss']:+.1f}% contribution {d['contribution']:+.1f}pp" for m, d in modes.items()])}
"""
    
    narrative = generate_narrative(report_text)
    html = build_html_email(week, total, stores, modes, narrative)
    return html, narrative

if __name__ == "__main__":
    print("Weekly Sales Report Agent")
    print("=" * 40)

    filepath = input("Enter Excel file path: ").strip()
    week = int(input("Enter week number to report on: "))
    recipient_input = input("Enter recipient email(s) (comma separated): ").strip()
    recipients = [r.strip() for r in recipient_input.split(",")]

    html, narrative = run_report(filepath, week)

    print("\nEXECUTIVE SUMMARY:")
    print(narrative)

    send = input("\nSend report by email? (y/n): ")
    if send.lower() == 'y':
        send_report_email(html, week, recipients)