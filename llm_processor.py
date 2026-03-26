import json
import google.generativeai as genai

def validate_job(job_data):
    """Uses Gemini to evaluate if the job meets the 3 criteria."""
    
    # Configure model to strictly return JSON
    model = genai.GenerativeModel(
        'gemini-2.5-flash', 
        generation_config={"response_mime_type": "application/json"}
    )
    
    prompt = f"""
    Review the following job description. Determine:
    1. Is it a remote job?
    2. Does it require English communication?
    3. Is the role relevant to an Executive Assistant or Administrative Assistant?
    
    Respond strictly with a JSON object containing three boolean keys: 
    "is_remote", "requires_english", "is_ea"

    Job Title: {job_data['Job Title']}
    Description: {job_data['Job Description']}
    """
    
    try:
        response = model.generate_content(prompt)
        result = json.loads(response.text)
        
        # Ensure all three criteria are True
        return result.get("is_remote") and result.get("requires_english") and result.get("is_ea")
    except Exception as e:
        print(f"Validation parsing error: {e}")
        return False

def summarize_description(job_data):
    """Summarizes and structures a raw job description into a concise format."""

    model = genai.GenerativeModel('gemini-2.5-flash')

    prompt = f"""
    Summarize the following job posting into a clean, structured format.
    Be concise — no fluff, no repeating the company name or title.

    Use this exact structure:
    **Role Overview:** (1-2 sentences on what the role does)
    **Key Responsibilities:** (3-5 bullet points)
    **Requirements:** (3-5 bullet points covering skills, experience, tools)
    **Compensation & Perks:** (only if mentioned, otherwise omit this section)

    Job Title: {job_data['Job Title']}
    Company: {job_data['Company Name']}
    Raw Description:
    {job_data['Job Description']}
    """

    response = model.generate_content(prompt)
    return response.text.strip()


def generate_message(job_data, system_prompt):
    """Generates the outreach message based on the founder's prompt."""
    
    model = genai.GenerativeModel(
        'gemini-2.5-flash',
        system_instruction=system_prompt
    )
    
    prompt = f"""
    Company: {job_data['Company Name']}
    Job Title: {job_data['Job Title']}
    Job Description: {job_data['Job Description']}
    """
    
    response = model.generate_content(prompt)
    return response.text.strip()
