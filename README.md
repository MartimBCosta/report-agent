# Weekly Sales Report Agent

Automated reporting agent that transforms raw Power BI exports into a formatted executive summary email — delivered every Monday morning without manual intervention.

## What it does

- Reads weekly Excel exports from Power BI (Net Sales, Tickets, Service Mode by store)
- Calculates SSS%, SST%, SSC% vs same week prior year across all stores
- Breaks down performance by store and service mode with contribution analysis
- Generates a human-sounding executive summary via Claude API
- Sends a professionally formatted HTML email to multiple recipients
- Runs automatically every Monday via Windows Task Scheduler

## Business impact

Replaces 1-2 hours of manual weekly reporting. Zero human touch after setup. Report lands in inboxes before the work day starts.

## Preview
![Report Email](email_preview.png)

## Stack

Python · Anthropic API · Gmail API · pandas · Windows Task Scheduler

## Project structure

## Project structure

    report_agent.py      # core logic: data loading, metrics, email builder
    run_scheduled.py     # non-interactive entry point for scheduled execution
    .env.example         # required environment variables

## Setup

1. Clone the repo
2. Install dependencies: `pip install anthropic pandas openpyxl google-auth google-auth-oauthlib google-api-python-client python-dotenv`
3. Copy `.env.example` to `.env` and add your Anthropic API key
4. Add Gmail OAuth credentials (`credentials.json`) from Google Cloud Console
5. Run `python report_agent.py` once to authenticate Gmail and generate `token.json`
6. Configure `run_scheduled.py` with your Excel file path and recipient emails
7. Schedule `run_scheduled.py` via Windows Task Scheduler to run every Monday

## Input format

Excel file exported from Power BI with columns:

`Country | Store | Year | Week | Net Sales | Tickets | Service Mode`