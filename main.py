import os
from dotenv import load_dotenv
import google.generativeai as genai

from scraper import fetch_jobs
from sheets import get_google_sheet, get_settings, get_processed_urls, append_job
from llm_processor import (
    validate_job,
    summarize_description,
    format_description_plain,
    generate_message,
)

# Load env variables for local testing
load_dotenv()

def main():
    print("Starting RAY Job Outreach Automation...")
    
    # Initialize Gemini API
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable not set.")
    genai.configure(api_key=api_key)
    
    # Initialize Google Sheets
    sheet = get_google_sheet()
    
    # Get settings and history from Sheets
    system_prompt, search_term = get_settings(sheet)
    processed_urls = get_processed_urls(sheet)
    print(f"Found {len(processed_urls)} previously processed jobs.")
    print(f"Using search term: {search_term}")
    print("Using fixed location: Remote")
    
    # 1. Scrape Jobs
    jobs = fetch_jobs(search_term=search_term)
    if not jobs:
        print("No jobs fetched from provider for this run.")
    
    validated_count = 0
    duplicate_count = 0
    rejected_count = 0
    error_count = 0
    
    for job in jobs:
        # Prevent processing duplicates
        if job['Job Posting URL'] in processed_urls:
            duplicate_count += 1
            continue
            
        print(f"\nEvaluating: {job['Job Title']} at {job['Company Name']}")
        
        # 2. Filter & Validate
        try:
            is_valid, reject_reason = validate_job(job)
            if not is_valid:
                print(f" -> Rejected: {reject_reason}")
                rejected_count += 1
                continue
                
            print(" -> Approved! Summarizing description...")
            
            # 3. Summarize & Structure the description (sheet styling applied in append_job)
            summary = summarize_description(job)
            job['description_summary'] = summary
            job['Job Description'] = format_description_plain(summary)
            
            # 4. Generate Message
            print(" -> Generating outreach message...")
            outreach_message = generate_message(job, system_prompt)
            
            # 5. Save to Google Sheet
            append_job(sheet, job, outreach_message)
            print(" -> Saved to Google Sheet.")
            validated_count += 1
            
        except Exception as e:
            print(f"Error processing job {job['Job Title']}: {e}")
            error_count += 1

    print(
        f"\nAutomation complete. {validated_count} new jobs added. "
        f"(duplicates skipped: {duplicate_count}, rejected: {rejected_count}, errors: {error_count})"
    )

if __name__ == "__main__":
    main()
