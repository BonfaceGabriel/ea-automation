import os
import json
import gspread
from google.oauth2.service_account import Credentials

def get_google_sheet():
    """Authenticates and returns the Google Sheet object."""
    scope =["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    
    creds_json = os.environ.get('GCP_SERVICE_ACCOUNT_JSON')
    if not creds_json:
        raise ValueError("GCP_SERVICE_ACCOUNT_JSON environment variable not set.")
    
    creds_json = creds_json.strip().strip("'\"")
    print(f"DEBUG creds_json (first 80 chars): {repr(creds_json[:80])}")
    creds_dict = json.loads(creds_json)
    creds = Credentials.from_service_account_info(creds_dict, scopes=scope)
    client = gspread.authorize(creds)
    
    sheet_id = os.environ.get('SPREADSHEET_ID')
    return client.open_by_key(sheet_id)

def get_system_prompt(sheet):
    """Reads the interchangeable LLM prompt from the 'Settings' tab."""
    settings_worksheet = sheet.worksheet("Settings")
    # Assuming the prompt is stored in cell B1
    return settings_worksheet.acell('B1').value

def get_processed_urls(sheet):
    """Returns a list of URLs already in the sheet to avoid duplicates."""
    jobs_worksheet = sheet.worksheet("Jobs")
    # URLs are in Column A (index 1)
    urls = jobs_worksheet.col_values(1)
    return set(urls)

def append_job(sheet, job_data, outreach_message):
    """Appends validated job and message to the Jobs sheet."""
    jobs_worksheet = sheet.worksheet("Jobs")
    row = [
        job_data['Job Posting URL'],
        job_data['Job Title'],
        job_data['Company Name'],
        job_data['Location'],
        job_data['Job Description'],
        outreach_message
    ]
    jobs_worksheet.append_row(row)
