import requests
import re

def fetch_jobs(search_term="assistant"):
    """
    Fetches job listings from Remotive API. 
    Remotive is a great source for remote jobs and doesn't block bots like Indeed.
    """
    url = f"https://remotive.com/api/remote-jobs?search={search_term}"
    print(f"Fetching jobs from {url}...")
    
    response = requests.get(url)
    response.raise_for_status()
    jobs_data = response.json().get('jobs', [])
    
    formatted_jobs =[]
    for job in jobs_data:
        # Strip HTML tags from description to save LLM tokens
        clean_description = re.sub(r'<[^>]+>', ' ', job.get('description', ''))
        clean_description = ' '.join(clean_description.split())[:3000] # Limit length

        formatted_jobs.append({
            "Job Title": job.get('title', ''),
            "Company Name": job.get('company_name', ''),
            "Location": job.get('candidate_required_location', 'Remote'),
            "Job Description": clean_description,
            "Job Posting URL": job.get('url', '')
        })
        
    print(f"Found {len(formatted_jobs)} jobs.")
    return formatted_jobs
