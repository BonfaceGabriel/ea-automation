import os
import re
import time
from html import unescape

import requests

REQUEST_TIMEOUT_SECONDS = 30
DEFAULT_MAX_RESULTS = 25
DESCRIPTION_CHAR_LIMIT = 3000
PAGE_SIZE = 10
FIXED_LOCATION = "Remote"
DEFAULT_GOOGLE_JOBS_LOCATION = ""
SERPAPI_ENDPOINT = "https://serpapi.com/search.json"
DEFAULT_SERPAPI_ENGINE = "google_jobs"
MAX_HTTP_RETRIES = 3
RETRY_BASE_SECONDS = 2.0


class JobSourceError(Exception):
    """Expected failure when external job source is unavailable/misconfigured."""


def _clean_text(value):
    if not value:
        return ""
    return re.sub(r"\s+", " ", unescape(value)).strip()


def _extract_provider_error_message(response):
    try:
        payload = response.json()
        if isinstance(payload, dict):
            msg = payload.get("error") or payload.get("message") or payload.get("detail")
            if msg:
                return str(msg).strip()
    except ValueError:
        pass
    raw = (response.text or "").strip()
    return raw[:300] if raw else ""


def _is_no_results_error(message):
    text = str(message or "").lower()
    return (
        "hasn't returned any results for this query" in text
        or "has not returned any results for this query" in text
        or "no results for this query" in text
    )


def _request_json_with_retries(session, url, params):
    """
    Retry transient API errors with exponential backoff.
    Raises on hard failures (auth, invalid request) after retries.
    """
    last_error = None
    for attempt in range(1, MAX_HTTP_RETRIES + 1):
        try:
            response = session.get(url, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
        except requests.RequestException as exc:
            last_error = exc
        else:
            if response.status_code in (429, 500, 502, 503, 504):
                last_error = JobSourceError(
                    f"HTTP {response.status_code} from provider on attempt {attempt}."
                )
            elif response.status_code in (401, 403):
                # Credentials/quota/permission issues are non-transient.
                details = _extract_provider_error_message(response)
                raise JobSourceError(
                    "Jobs API request was rejected (401/403). "
                    f"Check SERPAPI_API_KEY/account quota. Provider says: {details or 'no details'}"
                )
            elif not response.ok:
                details = _extract_provider_error_message(response)
                raise JobSourceError(
                    f"Jobs API request failed with HTTP {response.status_code}. "
                    f"Provider says: {details or 'no details'}"
                )
            else:
                try:
                    payload = response.json()
                except ValueError as exc:
                    raise JobSourceError(f"Provider returned non-JSON response: {exc}") from exc
                if isinstance(payload, dict) and payload.get("error"):
                    err_text = str(payload.get("error"))
                    if _is_no_results_error(err_text):
                        # Treat this as an empty result set so callers can try fallback queries.
                        return {"jobs_results": []}
                    raise JobSourceError(f"Provider error: {err_text}")
                return payload

        if attempt < MAX_HTTP_RETRIES:
            delay = RETRY_BASE_SECONDS ** attempt
            print(f"Retrying jobs API in {delay:.1f}s (attempt {attempt}/{MAX_HTTP_RETRIES})...")
            time.sleep(delay)

    raise JobSourceError(f"Jobs API request failed after retries: {last_error}")


def _normalize_job_url(raw_job):
    candidates = []
    for key in ("link", "job_url", "apply_link", "share_link"):
        value = raw_job.get(key)
        if value:
            candidates.append(str(value).strip())

    related_links = raw_job.get("related_links") or []
    if isinstance(related_links, list):
        for item in related_links:
            if not isinstance(item, dict):
                continue
            for key in ("link", "apply_link"):
                value = item.get(key)
                if value:
                    candidates.append(str(value).strip())

    apply_options = raw_job.get("apply_options") or []
    if isinstance(apply_options, list):
        for item in apply_options:
            if not isinstance(item, dict):
                continue
            for key in ("link", "apply_link"):
                value = item.get(key)
                if value:
                    candidates.append(str(value).strip())

    for url in candidates:
        if url:
            return url

    return ""


def _get_source_filter_set():
    """
    Optional source filters via env var JOB_SOURCE_FILTERS.
    Example: JOB_SOURCE_FILTERS=greenhouse,lever,workable
    """
    raw = (os.environ.get("JOB_SOURCE_FILTERS") or "").strip()
    if not raw:
        return set()
    return {part.strip().lower() for part in raw.split(",") if part.strip()}


def _matches_source_filter(raw_job, job_url, source_filters):
    """Return True if no filter is set, or if any source token matches."""
    if not source_filters:
        return True

    chunks = []
    if job_url:
        chunks.append(job_url)
    for key in ("via", "source", "company_name", "company"):
        value = raw_job.get(key)
        if value:
            chunks.append(str(value))

    related_links = raw_job.get("related_links") or []
    if isinstance(related_links, list):
        for item in related_links:
            if not isinstance(item, dict):
                continue
            for key in ("source", "title", "link", "apply_link"):
                value = item.get(key)
                if value:
                    chunks.append(str(value))

    apply_options = raw_job.get("apply_options") or []
    if isinstance(apply_options, list):
        for item in apply_options:
            if not isinstance(item, dict):
                continue
            for key in ("title", "link", "apply_link"):
                value = item.get(key)
                if value:
                    chunks.append(str(value))

    blob = " ".join(chunks).lower()
    return any(token in blob for token in source_filters)


def _normalize_serpapi_job(raw_job):
    title = _clean_text(raw_job.get("title") or "")
    company = _clean_text(raw_job.get("company_name") or raw_job.get("company") or "")
    location = _clean_text(raw_job.get("location") or FIXED_LOCATION)
    description = _clean_text(
        raw_job.get("description") or raw_job.get("snippet") or raw_job.get("summary") or ""
    )[:DESCRIPTION_CHAR_LIMIT]
    job_url = _normalize_job_url(raw_job)

    if not title or not job_url:
        return None

    return {
        "Job Title": title,
        "Company Name": company,
        "Location": location or FIXED_LOCATION,
        "Job Description": description,
        "Job Posting URL": job_url,
    }


def _extract_next_page_token(payload):
    if not isinstance(payload, dict):
        return None
    pagination = payload.get("serpapi_pagination") or {}
    if isinstance(pagination, dict):
        token = pagination.get("next_page_token")
        if token:
            return str(token).strip()
    token = payload.get("next_page_token")
    if token:
        return str(token).strip()
    return None


def _build_google_jobs_query_variants(search_term):
    """Try multiple query shapes because provider responses can vary by environment/time."""
    variants = []
    primary = f"{search_term} {FIXED_LOCATION}".strip()
    variants.append(primary)
    variants.append(f"{search_term} remote jobs".strip())
    variants.append(search_term.strip())
    deduped = []
    seen = set()
    for item in variants:
        key = item.lower()
        if item and key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped


def _fetch_jobs_serpapi(search_term, max_results):
    api_key = (os.environ.get("SERPAPI_API_KEY") or "").strip()
    if not api_key:
        raise JobSourceError("SERPAPI_API_KEY environment variable not set.")
    serpapi_engine = (os.environ.get("SERPAPI_ENGINE") or DEFAULT_SERPAPI_ENGINE).strip().lower()
    if serpapi_engine not in {"google_jobs", "indeed"}:
        print(
            f"Unsupported SERPAPI_ENGINE='{serpapi_engine}', "
            f"defaulting to '{DEFAULT_SERPAPI_ENGINE}'."
        )
        serpapi_engine = DEFAULT_SERPAPI_ENGINE

    session = requests.Session()
    all_jobs = []
    seen_urls = set()
    fallback_used = False
    source_filters = _get_source_filter_set()
    if source_filters:
        print(f"Applying source filter: {', '.join(sorted(source_filters))}")
    google_jobs_location = (
        os.environ.get("GOOGLE_JOBS_LOCATION", DEFAULT_GOOGLE_JOBS_LOCATION).strip()
        or DEFAULT_GOOGLE_JOBS_LOCATION
    )
    query_variants = (
        [search_term]
        if serpapi_engine == "indeed"
        else _build_google_jobs_query_variants(search_term)
    )

    for query_index, query_term in enumerate(query_variants, start=1):
        if len(all_jobs) >= max_results:
            break
        if serpapi_engine == "google_jobs":
            print(
                f"Using query variant {query_index}/{len(query_variants)}: '{query_term}' "
                f"(location hint: {google_jobs_location})"
            )

        next_page_token = None
        page_index = 0
        max_pages = max(1, ((max_results + PAGE_SIZE - 1) // PAGE_SIZE) + 2)

        while page_index < max_pages and len(all_jobs) < max_results:
            while True:
                if serpapi_engine == "indeed":
                    params = {
                        "engine": "indeed",
                        "q": search_term,
                        "l": FIXED_LOCATION,
                        "sort": "date",
                        "start": page_index * PAGE_SIZE,
                        "api_key": api_key,
                    }
                else:
                    params = {
                        "engine": "google_jobs",
                        "q": query_term,
                        "hl": "en",
                        "gl": "us",
                        "api_key": api_key,
                    }
                    if google_jobs_location:
                        params["location"] = google_jobs_location
                    if next_page_token:
                        params["next_page_token"] = next_page_token
                try:
                    payload = _request_json_with_retries(session, SERPAPI_ENDPOINT, params)
                    break
                except JobSourceError as exc:
                    if (
                        serpapi_engine == "indeed"
                        and "Unsupported `indeed` search engine" in str(exc)
                        and not fallback_used
                    ):
                        print(
                            "SerpApi does not support engine=indeed on this account; "
                            "falling back to engine=google_jobs."
                        )
                        serpapi_engine = "google_jobs"
                        fallback_used = True
                        query_variants = _build_google_jobs_query_variants(search_term)
                        query_term = query_variants[0]
                        next_page_token = None
                        page_index = 0
                        continue
                    if serpapi_engine == "google_jobs" and _is_no_results_error(exc):
                        payload = {"jobs_results": []}
                        break
                    raise

            # jobs_results is returned by jobs engines; organic_results is a soft fallback.
            jobs_results = payload.get("jobs_results") or payload.get("organic_results") or []
            if not isinstance(jobs_results, list) or not jobs_results:
                break

            page_added = 0
            for raw_job in jobs_results:
                if not isinstance(raw_job, dict):
                    continue
                job = _normalize_serpapi_job(raw_job)
                if not job:
                    continue
                if not _matches_source_filter(raw_job, job["Job Posting URL"], source_filters):
                    continue
                if job["Job Posting URL"] in seen_urls:
                    continue
                seen_urls.add(job["Job Posting URL"])
                all_jobs.append(job)
                page_added += 1
                if len(all_jobs) >= max_results:
                    break

            if page_added == 0:
                break
            if len(all_jobs) >= max_results:
                break

            if serpapi_engine == "google_jobs":
                next_page_token = _extract_next_page_token(payload)
                if not next_page_token:
                    break

            page_index += 1

    return all_jobs


def fetch_jobs(search_term="assistant"):
    """
    Fetches remote jobs via API provider (no page scraping).
    Returns an empty list on provider failure to keep scheduled runs alive.
    """
    max_results_raw = os.environ.get("INDEED_MAX_RESULTS", str(DEFAULT_MAX_RESULTS))
    try:
        max_results = max(1, int(max_results_raw))
    except ValueError:
        max_results = DEFAULT_MAX_RESULTS

    print(f"Fetching jobs from API: term='{search_term}', location='{FIXED_LOCATION}'")

    try:
        jobs = _fetch_jobs_serpapi(search_term=search_term, max_results=max_results)
        print(f"Found {len(jobs)} jobs from API.")
        if not jobs:
            print("No jobs returned by provider for this query.")
        return jobs
    except JobSourceError as exc:
        print(f"Jobs API fetch failed: {exc}")
        print("Continuing run with 0 fetched jobs.")
        return []
