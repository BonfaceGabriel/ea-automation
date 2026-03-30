import json
import os
import re
import time

import google.generativeai as genai


MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
DEFAULT_MIN_INTERVAL_SECONDS = 13.0  # Safe default for 5 req/min free tier.
DEFAULT_MAX_RETRIES = 6

_last_request_ts = 0.0


def _env_float(name, default):
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name, default):
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


MIN_INTERVAL_SECONDS = max(
    0.0, _env_float("GEMINI_MIN_INTERVAL_SECONDS", DEFAULT_MIN_INTERVAL_SECONDS)
)
MAX_RETRIES = max(1, _env_int("GEMINI_MAX_RETRIES", DEFAULT_MAX_RETRIES))


def _short_error(message, limit=260):
    text = re.sub(r"\s+", " ", str(message or "")).strip()
    if len(text) <= limit:
        return text
    return text[:limit] + "..."


def _is_rate_limited_error(message):
    msg = str(message).lower()
    return (
        "429" in msg
        or "quota exceeded" in msg
        or "rate limit" in msg
        or "retry in" in msg
    )


def _extract_retry_delay_seconds(message):
    text = str(message or "")
    m = re.search(r"Please retry in\s+([0-9]*\.?[0-9]+)s", text, flags=re.IGNORECASE)
    if m:
        return max(1.0, float(m.group(1)) + 1.0)

    m = re.search(r"retry_delay\s*\{\s*seconds:\s*(\d+)", text, flags=re.IGNORECASE)
    if m:
        return max(1.0, float(m.group(1)) + 1.0)
    return None


def _sleep_for_min_interval():
    global _last_request_ts
    if MIN_INTERVAL_SECONDS <= 0:
        return
    elapsed = time.monotonic() - _last_request_ts
    wait_for = MIN_INTERVAL_SECONDS - elapsed
    if wait_for > 0:
        time.sleep(wait_for)


def _generate_content_with_retry(model, prompt, task_name):
    global _last_request_ts
    last_exc = None
    for attempt in range(1, MAX_RETRIES + 1):
        _sleep_for_min_interval()
        try:
            response = model.generate_content(prompt)
            _last_request_ts = time.monotonic()
            return response
        except Exception as exc:
            _last_request_ts = time.monotonic()
            last_exc = exc
            if not _is_rate_limited_error(exc):
                raise

            if attempt >= MAX_RETRIES:
                break

            delay = _extract_retry_delay_seconds(exc)
            if delay is None:
                delay = max(MIN_INTERVAL_SECONDS, 15.0)
            print(
                f"{task_name}: Gemini rate limit hit; retrying in {delay:.1f}s "
                f"(attempt {attempt}/{MAX_RETRIES})"
            )
            time.sleep(delay)

    raise RuntimeError(f"{task_name} failed after retries: {_short_error(last_exc)}")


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
        MODEL_NAME,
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
        response = _generate_content_with_retry(model, prompt, "Validation")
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
        err = f"Validation error: {_short_error(e)}"
        print(err)
        return False, err


def summarize_description(job_data):
    """
    Summarizes the posting into structured sections for Google Sheets styling
    (bold headers, bullets) applied in sheets.py.
    Returns a dict with role_overview, key_responsibilities, requirements, compensation.
    """
    model = genai.GenerativeModel(
        MODEL_NAME,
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
        response = _generate_content_with_retry(model, prompt, "Summarization")
        data = json.loads(response.text)
        return {
            "role_overview": (data.get("role_overview") or "").strip(),
            "key_responsibilities": list(data.get("key_responsibilities") or []),
            "requirements": list(data.get("requirements") or []),
            "compensation": data.get("compensation"),
        }
    except Exception as e:
        print(f"Summarize error: {_short_error(e)}")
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
        MODEL_NAME,
        system_instruction=system_prompt
    )
    
    prompt = f"""
    Company: {job_data['Company Name']}
    Job Title: {job_data['Job Title']}
    Job Description: {job_data['Job Description']}
    """
    
    try:
        response = _generate_content_with_retry(model, prompt, "Outreach generation")
        return response.text.strip()
    except Exception as e:
        print(f"Outreach generation error: {_short_error(e)}")
        company = job_data.get("Company Name", "the company")
        role = job_data.get("Job Title", "the role")
        return (
            f"Hi {company} team,\n\n"
            f"I came across your {role} opening and would love to support your hiring needs. "
            "I can help with efficient sourcing, outreach, and candidate coordination for remote EA/Admin roles.\n\n"
            "If helpful, I can share a short plan tailored to this role.\n\n"
            "Best,\n"
            "RAY"
        )
