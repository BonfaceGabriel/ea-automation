# RAY Job Outreach Automation - User Guide

This project helps your team find and act on Executive/Admin Assistant opportunities faster. It fetches job posts from multiple boards via API, filters for fit using Gemini, summarizes job descriptions into a readable format, generates outreach text, and writes everything to Google Sheets.

## What the System Does

1. Fetches jobs via API (SerpApi provider, `google_jobs` engine) across multiple boards.
2. Validates whether each job is remote, English-speaking, and relevant to EA/Admin Assistant support.
3. Summarizes each approved job description into a concise, structured format.
4. Generates an outreach message for sales.
5. Appends results to the `Jobs` tab in your Google Sheet.

---

## 1) Install the Necessary Packages

### Prerequisites
- Python 3.10+ (3.12 recommended)
- A Google Sheet you can edit
- Gemini API key
- SerpApi key (for Indeed API access)
- Google service account JSON credentials

### Installation Steps
1. Clone the repository:
   ```bash
   git clone <repo-url>
   cd ray-ea-automation
   ```

2. Create and activate a virtual environment (recommended):
   ```bash
   python -m venv env
   ```
   Windows (PowerShell):
   ```bash
   .\env\Scripts\Activate.ps1
   ```
   Windows (cmd):
   ```bash
   env\Scripts\activate.bat
   ```
   macOS/Linux:
   ```bash
   source env/bin/activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Create a local environment file:
   ```bash
   copy .env.example .env
   ```
   Fill `.env` with:
   - `GEMINI_API_KEY`
   - `SPREADSHEET_ID`
   - Optional: `GEMINI_MIN_INTERVAL_SECONDS` (default in code: `13`)
   - Optional: `GEMINI_MAX_RETRIES` (default in code: `6`)
   - `SERPAPI_API_KEY`
   - Optional: `SERPAPI_ENGINE` (default: `google_jobs`)
   - Optional: `JOB_SOURCE_FILTERS` (comma-separated source names like `greenhouse,lever,workable`)
   - Optional: `GOOGLE_JOBS_LOCATION` (default: blank; do not constrain geo)
   - Optional: `INDEED_MAX_RESULTS` (default: `25`)
   - `GCP_SERVICE_ACCOUNT_JSON` (full service account JSON string)

5. Share your Google Sheet with the service account email (Editor access).

---

## 2) How to Run the Script

From the project folder:

```bash
python main.py
```

The script will:
- read your settings and existing job URLs from Google Sheets,
- pull new jobs,
- validate and summarize them,
- generate outreach messages,
- append new rows to the `Jobs` tab.

---

## 3) How to Adjust Search Filters and Update the LLM Prompt

### A) Adjust search term (no code needed)
Open your Google Sheet `Settings` tab and edit:
- `A2`: `Search Term`
- `B2`: your desired term (for example: `executive assistant`, `administrative assistant`, `virtual assistant`)

The script reads `Settings!B2` on each run and uses it in the jobs API query.
Location is fixed to `Remote` by default in code.
If you want to narrow to specific boards, set `JOB_SOURCE_FILTERS` in `.env`.

If you need stricter eligibility criteria beyond search terms, update instructions in `llm_processor.py` inside `validate_job()`.

### B) Update the outreach prompt (no code needed)
Open your Google Sheet:
1. Go to the `Settings` tab.
2. Use this key/value layout:
   - `A1`: `System Prompt`
   - `B1`: your prompt text
   - `A2`: `Search Term`
   - `B2`: your editable search term (example: `executive assistant`)
3. Save. The next run automatically uses these values.

Tip: Keep prompts clear and outcome-focused (tone, length, CTA, personalization rules).

---

## 4) Troubleshooting Common Issues

### Problem: `JSONDecodeError` for `GCP_SERVICE_ACCOUNT_JSON`
Cause:
- The JSON in `.env` is malformed, truncated, or badly quoted.

Fix:
- Ensure the JSON is complete and valid.
- Ensure keys/strings use double quotes.
- Keep it as one valid JSON string in `.env`.

### Problem: Google Sheets authentication/permission errors
Cause:
- Service account is not shared on the sheet or wrong sheet ID.

Fix:
- Share the sheet with the service account email from your JSON file.
- Verify `SPREADSHEET_ID` in `.env`.

### Problem: No new jobs added
Cause:
- Search term returned no new relevant jobs.
- URLs already exist (duplicate prevention).
- Jobs were rejected by validation criteria.

Fix:
- Broaden search terms.
- Review console output to see where jobs are rejected.
- Confirm the `Jobs` sheet contains only truly processed rows.

### Problem: Gemini errors (auth/quota/rate limits)
Fix:
- Confirm `GEMINI_API_KEY` is valid.
- Check Gemini quota/billing status.
- Keep `GEMINI_MIN_INTERVAL_SECONDS=13` (or higher on free tier) to avoid request bursts.
- Increase `GEMINI_MAX_RETRIES` if you want the script to wait longer and continue after 429s.

### Problem: Jobs API returns too few jobs
Cause:
- API key issues, quota limits, or temporary provider-side throttling.
- Search result variability between environments (cloud runner vs local) for the same query.

Fix:
- Confirm `SERPAPI_API_KEY` is valid in `.env` (or GitHub secret).
- Check SerpApi account quota/usage.
- Lower `INDEED_MAX_RESULTS` in `.env` to reduce API volume.
- Remove or relax `JOB_SOURCE_FILTERS` if you set it too strictly.
- Keep `GOOGLE_JOBS_LOCATION` blank to avoid constraining geography; set it only if you want location-bounded results.
- Search is already locked to `Remote`; tune only search term and result count.

### Problem: `Unsupported indeed search engine`
Cause:
- Your SerpApi account/path does not support `engine=indeed`.

Fix:
- Set `SERPAPI_ENGINE=google_jobs` in `.env`.
- The automation will use Google Jobs API results directly.
- If `SERPAPI_ENGINE=indeed` is set accidentally, the script auto-falls back to `google_jobs`.

---

## 5) How Sales Reps Should Use the Google Sheet

### Expected tabs and columns
- `Jobs` tab columns:
  - A: Job Posting URL
  - B: Job Title
  - C: Company Name
  - D: Location
  - E: Structured Job Description Summary
  - F: LLM-Generated Outreach Message
- `Settings` tab:
  - `A1`: `System Prompt`
  - `B1`: current outreach prompt
  - `A2`: `Search Term`
  - `B2`: current editable search term used by the scraper

### Daily workflow for sales reps
1. Open `Jobs` and sort by newest rows.
2. Read column `E` to quickly understand role fit.
3. Use column `F` as a starting outreach draft and personalize it.
4. Open the link in column `A` and apply or contact the hiring team.

### Practical usage tips
- If outreach feels off-brand, update `Settings!B1`.
- If too many irrelevant jobs appear, tighten search/validation.
- If too few jobs appear, broaden search terms.

---

## GitHub Automation (Configured)

Automation is already set up in `.github/workflows/schedule.yml`.

### Current schedule
- Runs **daily at 08:00 UTC** using cron: `0 8 * * *`
- Also supports **manual run** via `workflow_dispatch`

### Required repository secrets
- `GEMINI_API_KEY`
- `SERPAPI_API_KEY`
- `SPREADSHEET_ID`
- `GCP_SERVICE_ACCOUNT_JSON`

### How to use it
1. Open your GitHub repository.
2. Go to **Actions**.
3. Select **Daily Job Scraper & Outreach Generator**.
4. Click **Run workflow** to trigger it immediately (useful for testing prompt/search updates).
5. Open the latest run to view logs and confirm rows were added to the `Jobs` sheet.

### How to change the schedule
Edit `.github/workflows/schedule.yml` and update the cron expression under:

```yaml
on:
  schedule:
    - cron: '0 8 * * *'
```

Commit and push the change. The new schedule applies automatically.
