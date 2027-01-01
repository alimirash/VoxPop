"""Independent local-LLM correction pipeline for meeting transcripts.

Correction is intentionally limited to text.  The model receives segment ids
and text, and returns only new text for those ids.  Speakers, timestamps and
order never come from model output.  The result is a proposal; nothing in this
module writes a session file.
"""
from __future__ import annotations

import http.client
import json
import re
import ssl
from urllib.parse import urlsplit

from . import model

MAX_CHARS_PER_REQUEST = 7000
MAX_SEGMENTS_PER_REQUEST = 80


class CorrectionError(Exception):
    pass


def _endpoint(base: str) -> str:
    clean = (base or "").strip().rstrip("/")
    if not clean:
        raise CorrectionError("The local LLM URL is not configured")
    if not clean.startswith(("http://", "https://")):
        raise CorrectionError("The local LLM URL must start with http:// or https://")
    if clean.endswith("/chat/completions"):
        return clean
    return clean + "/chat/completions"


def _parse_json_object(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        value = json.loads(text)
    except ValueError as exc:
        # Local models sometimes wrap a single JSON object in prose.  Extract
        # only a fenced/braced object and still validate every id below.
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise CorrectionError("The model did not return a JSON object") from exc
        try:
            value = json.loads(text[start:end + 1])
        except ValueError as inner:
            raise CorrectionError("The model returned invalid JSON") from inner
    if not isinstance(value, dict):
        raise CorrectionError("The model must return an object keyed by segment id")
    return value


def _chunks(items: list[dict]) -> list[list[dict]]:
    chunks: list[list[dict]] = []
    current: list[dict] = []
    size = 0
    for item in items:
        length = len(item["text"]) + len(item["id"]) + 16
        if current and (size + length > MAX_CHARS_PER_REQUEST
                        or len(current) >= MAX_SEGMENTS_PER_REQUEST):
            chunks.append(current)
            current, size = [], 0
        current.append(item)
        size += length
    if current:
        chunks.append(current)
    return chunks


def _request(endpoint: str, model_name: str, system_prompt: str, items: list[dict],
             timeout: float, connect_timeout: float, key: str) -> dict:
    payload = {
        "model": model_name,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    "Correct only the text fields of these transcript segments. "
                    "Return a JSON object whose keys are exactly the supplied ids and "
                    "whose values are corrected strings. Do not add commentary.\n\n"
                    + json.dumps({"segments": items}, ensure_ascii=False)
                ),
            },
        ],
    }
    parsed = urlsplit(endpoint)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise CorrectionError("The local LLM URL is invalid")
    connection_class = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    kwargs = {"timeout": float(connect_timeout)}
    if parsed.scheme == "https":
        kwargs["context"] = ssl.create_default_context()
    connection = connection_class(parsed.hostname, parsed.port, **kwargs)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    try:
        connection.connect()
        if connection.sock is not None:
            connection.sock.settimeout(float(timeout))
        connection.request("POST", path, body=json.dumps(payload).encode("utf-8"), headers=headers)
        response = connection.getresponse()
        limit = 4 * 1024 * 1024
        raw = response.read(limit + 1)
        if response.status >= 400:
            raise CorrectionError(f"The model server returned HTTP {response.status}")
        if len(raw) > limit:
            raise CorrectionError("The model response was too large")
        data = json.loads(raw.decode("utf-8", "replace"))
    except CorrectionError:
        raise
    except (OSError, http.client.HTTPException, TimeoutError, ValueError) as exc:
        raise CorrectionError(f"Could not reach the model: {exc}") from exc
    finally:
        connection.close()
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise CorrectionError("The model response did not contain a message") from exc
    if not isinstance(content, str):
        raise CorrectionError("The model response was not text")
    return _parse_json_object(content)


def build_proposal(session: dict, settings: dict, api_key: str = "", progress=None) -> dict:
    """Generate an unapplied correction proposal for non-user-edited segments."""
    endpoint = _endpoint(settings.get("llm_url", ""))
    model_name = str(settings.get("llm_model", "") or "").strip()
    if not model_name:
        raise CorrectionError("A model name is required for LLM correction")
    prompt = str(settings.get("llm_prompt", "") or "").strip()
    if not prompt:
        raise CorrectionError("The correction prompt cannot be empty")
    timeout = float(settings.get("llm_timeout", 120) or 120)
    connect_timeout = float(settings.get("llm_connect_timeout", 10) or 10)
    segments = [
        s for s in session.get("segments", [])
        if not s.get("hidden") and s.get("origin") != "user"
    ]
    if not segments:
        return model.propose_correction(session, {})
    items = [{"id": s["id"], "text": s["working_text"]} for s in segments]
    all_changes: dict[str, str] = {}
    chunks = _chunks(items)
    for index, chunk in enumerate(chunks):
        if progress is not None:
            progress(index, len(chunks))
        answer = _request(endpoint, model_name, prompt, chunk, timeout, connect_timeout, api_key)
        allowed = {item["id"] for item in chunk}
        for sid, text in answer.items():
            # Unknown ids are discarded, never used to create segments.  Fields
            # such as speaker or timestamp in model output are ignored.
            if sid in allowed and isinstance(text, str) and text.strip():
                all_changes[sid] = text.strip()
    return model.propose_correction(session, all_changes)
