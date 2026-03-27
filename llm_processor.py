import json
import google.generativeai as genai

def _fallback_rejection_reason(result):
    """Build a short reason from booleans if the model did not supply one."""
    missing = []
    if not result.get("is_remote"):
        missing.append("remote work")
    if not result.get("requires_english"):
        missing.append("English communication")
    if not result.get("is_ea"):
        missing.append("EA/Admin Assistant relevance")
    if not missing:
        return "Criteria not all met (see flags)."
    return "Did not meet: " + ", ".join(missing) + "."


def validate_job(job_data):
    """
    Uses Gemini to evaluate if the job meets the 3 criteria.
    Returns (is_valid: bool, reason: str). reason is empty when valid; otherwise explains rejection.
    """
    model = genai.GenerativeModel(
        'gemini-2.5-flash',
        generation_config={"response_mime_type": "application/json"},
    )

    prompt = f"""
    Review the following job description. Determine:
    1. Is it a remote job?
    2. Does it require English communication?
    3. Is the role relevant to an Executive Assistant or Administrative Assistant?

    Respond strictly with a JSON object with these keys:
    - "is_remote": boolean
    - "requires_english": boolean
    - "is_ea": boolean
    - "rejection_reason": string — if all three booleans are true, use an empty string.
      If any is false, write one concise sentence (max ~25 words) stating which criteria failed and briefly why.

    Job Title: {job_data['Job Title']}
    Description: {job_data['Job Description']}
    """

    try:
        response = model.generate_content(prompt)
        result = json.loads(response.text)
        is_remote = bool(result.get("is_remote"))
        requires_english = bool(result.get("requires_english"))
        is_ea = bool(result.get("is_ea"))
        ok = is_remote and requires_english and is_ea
        if ok:
            return True, ""
        reason = (result.get("rejection_reason") or "").strip()
        if not reason:
            reason = _fallback_rejection_reason(result)
        return False, reason
    except Exception as e:
        err = f"Validation parsing error: {e}"
        print(err)
        return False, err


def summarize_description(job_data):
    """
    Summarizes the posting into structured sections for Google Sheets styling
    (bold headers, bullets) applied in sheets.py.
    Returns a dict with role_overview, key_responsibilities, requirements, compensation.
    """
    model = genai.GenerativeModel(
        'gemini-2.5-flash',
        generation_config={"response_mime_type": "application/json"}
    )

    schema_hint = """
    Respond with a single JSON object only, with these keys:
    - "role_overview": string, 1-2 sentences, no fluff
    - "key_responsibilities": array of 3-6 short strings (no leading bullets in strings)
    - "requirements": array of 3-6 short strings (skills, experience, tools)
    - "compensation": string or null; use null if not mentioned in the posting
    """

    prompt = f"""
    Summarize this job posting for a sales rep skimming a spreadsheet.
    Be concise. Do not repeat the company name or job title in every line.
    {schema_hint}

    Job Title: {job_data['Job Title']}
    Company: {job_data['Company Name']}
    Raw Description:
    {job_data['Job Description']}
    """

    try:
        response = model.generate_content(prompt)
        data = json.loads(response.text)
        return {
            "role_overview": (data.get("role_overview") or "").strip(),
            "key_responsibilities": list(data.get("key_responsibilities") or []),
            "requirements": list(data.get("requirements") or []),
            "compensation": data.get("compensation"),
        }
    except Exception as e:
        print(f"Summarize JSON error: {e}")
        return {
            "role_overview": (job_data.get("Job Description") or "")[:800],
            "key_responsibilities": [],
            "requirements": [],
            "compensation": None,
        }


def format_description_plain(summary):
    """Flat text for LLM outreach step (same content as the sheet, without cell styling)."""
    lines = []
    lines.append("Role Overview\n" + summary["role_overview"])
    if summary["key_responsibilities"]:
        lines.append(
            "Key Responsibilities\n"
            + "\n".join(f"• {x}" for x in summary["key_responsibilities"])
        )
    if summary["requirements"]:
        lines.append(
            "Requirements\n" + "\n".join(f"• {x}" for x in summary["requirements"])
        )
    comp = summary.get("compensation")
    if comp and str(comp).strip():
        lines.append("Compensation & Perks\n" + str(comp).strip())
    return "\n\n".join(lines)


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
