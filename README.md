# Executive Assistant Job Outreach Automation

This automation pipeline proactively searches for Executive and Admin Assistant roles, uses AI to validate if they are remote and English-speaking, generates a personalized outreach message, and logs everything to a Google Sheet for the sales team.

## How it works (The Architecture)
1. **Scraping:** Fetches live job postings from the Remotive API (bypassing scraping blockers).
2. **Filtering:** Uses Google Gemini (`gemini-2.5-flash`) to strictly evaluate remote capability, English requirement, and EA relevancy.
3. **Generation:** Uses Google Gemini (`gemini-2.5-flash`) to write personalized outreach messages.
4. **Integration:** Synchronizes seamlessly with a Google Sheet.
5. **Automation:** Scheduled to run daily via GitHub Actions.

## Google Sheet Setup
Create a Google Sheet and create two tabs:
1. **Tab 1: `Jobs`**
   - Columns (A to F): `Job Posting URL` | `Job Title` | `Company Name` | `Location` | `Job Description` | `LLM-Generated Outreach Message`
2. **Tab 2: `Settings`**
   - Cell A1: `System Prompt`
   - Cell B1: *(Paste your desired LLM prompt here. e.g., "You are an expert SDR writing to hiring managers. Write a 3-sentence outreach email proposing our fractional EA services. Be concise, polite, and persuasive. Use the job description context provided.")*

## Installation & Local Testing

1. **Clone the repository:**
   ```bash
   git clone <repo-url>
   cd ray-ea-automation
   ```
2. **Install necessary packages:**
   ```bash
   pip install -r requirements.txt
   ```
3. **Set up Environment Variables:**
   Rename `.env.example` to `.env`. Add your Gemini API key, Spreadsheet ID (found in the Google Sheet URL), and your Google Cloud Service Account JSON credentials.
   *(Note: Share your Google Sheet with the email address inside your Google Service Account JSON file with "Editor" permissions).*

4. **Run the script locally:**
   ```bash
   python main.py
   ```

## GitHub (repository & Actions)

1. **Initialize and push** (from the project folder, in Git Bash or a terminal that supports your path):
   ```bash
   git init
   git add .
   git commit -m "Initial commit: RAY EA job outreach automation"
   ```
   On GitHub: **New repository** → create an empty repo (no README). Then:
   ```bash
   git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
   git branch -M main
   git push -u origin main
   ```

2. **Repository secrets** (required for the daily workflow): **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `GEMINI_API_KEY` — from [Google AI Studio](https://aistudio.google.com/apikey)
   - `SPREADSHEET_ID` — the ID in your Google Sheet URL (`https://docs.google.com/spreadsheets/d/SPREADSHEET_ID/edit`)
   - `GCP_SERVICE_ACCOUNT_JSON` — paste the **entire** service account JSON as the secret value (one block is fine; GitHub stores it securely). The workflow passes it to `GCP_SERVICE_ACCOUNT_JSON` exactly like a local `.env`.

3. **Run once manually:** **Actions** → **Daily Job Scraper & Outreach Generator** → **Run workflow**. Scheduled runs use the same secrets at 08:00 UTC daily.

4. **Default branch:** Ensure the default branch on GitHub is `main` (or edit `.github/workflows/schedule.yml` if you use another name).

## Adjusting Parameters & Prompts
* **Updating the LLM Prompt:** The founder does not need to touch the code. Simply open the Google Sheet, go to the Settings tab, and change the text in Cell B1. The Python script automatically reads this cell on its next run.
* **Adjusting Search Filters:** Open `scraper.py` and modify the `search_term` parameter in `fetch_jobs(search_term="assistant")`.

## Troubleshooting
* **No new jobs added?** The script checks the Google Sheet for URLs to prevent duplicates. If no new jobs match the API, none will be added.
* **Google Sheets Auth Error:** Ensure the Google Sheet is shared with the client email found in your GCP JSON credentials file.
* **Changes in Website Layouts:** Because this script uses the official Remotive API rather than scraping raw HTML from job boards, it is highly resilient to website layout changes.
