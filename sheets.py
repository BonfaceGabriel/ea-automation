import os
import json
import re
import gspread
from google.oauth2.service_account import Credentials


def get_google_sheet():
    """Authenticates and returns the Google Sheet object."""
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]

    creds_json = os.environ.get('GCP_SERVICE_ACCOUNT_JSON')
    if not creds_json:
        raise ValueError("GCP_SERVICE_ACCOUNT_JSON environment variable not set.")

    creds_json = creds_json.strip().strip("'\"")
    creds_dict = json.loads(creds_json)
    creds = Credentials.from_service_account_info(creds_dict, scopes=scope)
    client = gspread.authorize(creds)

    sheet_id = os.environ.get('SPREADSHEET_ID')
    return client.open_by_key(sheet_id)


def get_settings(sheet):
    """
    Reads configurable settings from the 'Settings' tab.

    Supported layouts:
    1) Two-column key/value (recommended):
       A1=System Prompt, B1=<value>
       A2=Search Term,   B2=<value>
    2) Header row:
       A1=System Prompt, B1=Search Term
       A2=<prompt>,      B2=<search term>
    3) Backward compatibility:
       B1 contains prompt only.
    """
    settings_worksheet = sheet.worksheet("Settings")
    values = settings_worksheet.get_all_values()

    system_prompt = ""
    search_term = "assistant"

    if not values:
        return system_prompt, search_term

    key_values = {}
    for row in values:
        if len(row) >= 2:
            key = (row[0] or "").strip().lower()
            value = (row[1] or "").strip()
            if key and value:
                key_values[key] = value

    if key_values:
        system_prompt = (
            key_values.get("system prompt")
            or key_values.get("prompt")
            or key_values.get("llm prompt")
            or system_prompt
        )
        search_term = (
            key_values.get("search term")
            or key_values.get("search")
            or key_values.get("job search term")
            or search_term
        )

    if not system_prompt and len(values) >= 2 and len(values[0]) >= 2:
        header_prompt = (values[0][0] or "").strip().lower()
        header_search = (values[0][1] or "").strip().lower()
        if "prompt" in header_prompt and len(values[1]) >= 1:
            system_prompt = (values[1][0] or "").strip()
        if "search" in header_search and len(values[1]) >= 2:
            search_term = (values[1][1] or "").strip() or search_term

    if not system_prompt:
        system_prompt = (settings_worksheet.acell("B1").value or "").strip()

    if not search_term:
        search_term = "assistant"

    return system_prompt, search_term


def get_system_prompt(sheet):
    """Backward-compatible helper for code paths expecting only a prompt."""
    system_prompt, _ = get_settings(sheet)
    return system_prompt


def get_processed_urls(sheet):
    """Returns a list of URLs already in the sheet to avoid duplicates."""
    jobs_worksheet = sheet.worksheet("Jobs")
    urls = jobs_worksheet.col_values(1)
    return set(urls)


def _normalize_outreach_text(text):
    """
    Make long messages easier to read in a cell: paragraph breaks after sentences
    when the model returns one dense block (no newlines).
    """
    text = (text or "").strip()
    if not text or "\n" in text:
        return text
    if len(text) < 160:
        return text
    parts = re.split(r"(?<=[.!?])\s+", text)
    if len(parts) <= 1:
        return text
    return "\n\n".join(p.strip() for p in parts if p.strip())


def _build_description_string_and_format_runs(summary):
    """
    Build cell text and Google Sheets textFormatRuns: bold section titles,
    bullet lines, blank lines between sections.
    """
    parts = []
    runs = []
    offset = 0

    def add_header(title):
        nonlocal offset
        start = offset
        parts.append(title)
        parts.append("\n")
        runs.append({"startIndex": start, "format": {"bold": True}})
        runs.append({"startIndex": start + len(title), "format": {"bold": False}})
        offset += len(title) + 1

    def add_paragraph(text):
        nonlocal offset
        t = text.strip()
        parts.append(t)
        parts.append("\n\n")
        offset += len(t) + 2

    def add_bullets(items):
        nonlocal offset
        for item in items:
            line = f"• {item.strip()}\n"
            parts.append(line)
            offset += len(line)
        parts.append("\n")
        offset += 1

    add_header("Role Overview")
    add_paragraph(summary.get("role_overview") or "")

    if summary.get("key_responsibilities"):
        add_header("Key Responsibilities")
        add_bullets(summary["key_responsibilities"])

    if summary.get("requirements"):
        add_header("Requirements")
        add_bullets(summary["requirements"])

    comp = summary.get("compensation")
    if comp and str(comp).strip():
        add_header("Compensation & Perks")
        add_paragraph(str(comp))

    full_text = "".join(parts).rstrip() + "\n"
    runs.sort(key=lambda r: r["startIndex"])
    return full_text, runs


def _apply_description_cell_styling(spreadsheet, worksheet, row_1based, summary):
    """Bold headers, bullets, wrap text for column E (index 4)."""
    full_text, fmt_runs = _build_description_string_and_format_runs(summary)
    sheet_id = worksheet.id
    row_idx = row_1based - 1
    col_idx = 4  # Column E

    body = {
        "requests": [
            {
                "updateCells": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": row_idx,
                        "endRowIndex": row_idx + 1,
                        "startColumnIndex": col_idx,
                        "endColumnIndex": col_idx + 1,
                    },
                    "rows": [
                        {
                            "values": [
                                {
                                    "userEnteredValue": {"stringValue": full_text},
                                    "textFormatRuns": fmt_runs,
                                }
                            ]
                        }
                    ],
                    "fields": "userEnteredValue,textFormatRuns",
                }
            },
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": row_idx,
                        "endRowIndex": row_idx + 1,
                        "startColumnIndex": col_idx,
                        "endColumnIndex": col_idx + 1,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "wrapStrategy": "WRAP",
                            "verticalAlignment": "TOP",
                            "horizontalAlignment": "LEFT",
                            "textFormat": {"fontSize": 11},
                            "padding": {
                                "top": 8,
                                "right": 10,
                                "bottom": 8,
                                "left": 10,
                            },
                        }
                    },
                    "fields": (
                        "userEnteredFormat.wrapStrategy,"
                        "userEnteredFormat.verticalAlignment,"
                        "userEnteredFormat.horizontalAlignment,"
                        "userEnteredFormat.textFormat,"
                        "userEnteredFormat.padding"
                    ),
                }
            },
        ]
    }
    spreadsheet.batch_update(body)


def _apply_outreach_message_cell_styling(spreadsheet, worksheet, row_1based):
    """
    Outreach column (F): right-aligned, wrapped, padded — easy to scan next to description.
    """
    sheet_id = worksheet.id
    row_idx = row_1based - 1
    col_idx = 5  # Column F

    body = {
        "requests": [
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": row_idx,
                        "endRowIndex": row_idx + 1,
                        "startColumnIndex": col_idx,
                        "endColumnIndex": col_idx + 1,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "wrapStrategy": "WRAP",
                            "verticalAlignment": "TOP",
                            "horizontalAlignment": "LEFT",
                            "textFormat": {"fontSize": 11},
                            "padding": {
                                "top": 8,
                                "right": 10,
                                "bottom": 8,
                                "left": 10,
                            },
                        }
                    },
                    "fields": (
                        "userEnteredFormat.wrapStrategy,"
                        "userEnteredFormat.verticalAlignment,"
                        "userEnteredFormat.horizontalAlignment,"
                        "userEnteredFormat.textFormat,"
                        "userEnteredFormat.padding"
                    ),
                }
            }
        ]
    }
    spreadsheet.batch_update(body)


def _apply_first_four_columns_styling(spreadsheet, worksheet, row_1based):
    """Columns A–D: centered horizontally, middle vertically."""
    sheet_id = worksheet.id
    row_idx = row_1based - 1

    body = {
        "requests": [
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": row_idx,
                        "endRowIndex": row_idx + 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": 4,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "wrapStrategy": "WRAP",
                            "verticalAlignment": "MIDDLE",
                            "horizontalAlignment": "CENTER",
                            "textFormat": {"fontSize": 11},
                            "padding": {
                                "top": 8,
                                "right": 8,
                                "bottom": 8,
                                "left": 8,
                            },
                        }
                    },
                    "fields": (
                        "userEnteredFormat.wrapStrategy,"
                        "userEnteredFormat.verticalAlignment,"
                        "userEnteredFormat.horizontalAlignment,"
                        "userEnteredFormat.textFormat,"
                        "userEnteredFormat.padding"
                    ),
                }
            }
        ]
    }
    spreadsheet.batch_update(body)


def append_job(sheet, job_data, outreach_message):
    """Appends a row, then formats columns A–F for readability."""
    jobs_worksheet = sheet.worksheet("Jobs")
    summary = job_data.get("description_summary") or {}
    plain_fallback = job_data.get("Job Description") or ""
    outreach_display = _normalize_outreach_text(outreach_message)

    row = [
        job_data['Job Posting URL'],
        job_data['Job Title'],
        job_data['Company Name'],
        job_data['Location'],
        plain_fallback,
        outreach_display,
    ]
    jobs_worksheet.append_row(row)

    last_row = len(jobs_worksheet.col_values(1))
    try:
        _apply_first_four_columns_styling(sheet, jobs_worksheet, last_row)
    except Exception as e:
        print(f"Could not apply sheet styling to columns A–D: {e}")
    if summary and (summary.get("role_overview") or summary.get("key_responsibilities") or summary.get("requirements")):
        try:
            _apply_description_cell_styling(sheet, jobs_worksheet, last_row, summary)
        except Exception as e:
            print(f"Could not apply sheet styling to description cell: {e}")
    try:
        _apply_outreach_message_cell_styling(sheet, jobs_worksheet, last_row)
    except Exception as e:
        print(f"Could not apply sheet styling to outreach message cell: {e}")
