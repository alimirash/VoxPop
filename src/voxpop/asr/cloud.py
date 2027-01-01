"""OpenAI-compatible /v1/audio/transcriptions client (stdlib only)."""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
import uuid

from ..core import config


class TranscribeError(Exception):
    pass


def _env(name: str, default: str = "") -> str:
    return config.env_value(name, default)


def _multipart(fields: dict, filename: str, wav: bytes):
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        )
    parts.append(
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            f'filename="{filename}"\r\nContent-Type: audio/wav\r\n\r\n'
        ).encode()
        + wav
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def transcribe(wav: bytes, url: str, timeout: float = 120, *,
               language: str | None = None, model: str | None = None) -> str:
    key = _env("VOXPOP_API_KEY")
    language = language or _env("VOXPOP_LANGUAGE")
    model = model or _env("VOXPOP_MODEL", "")
    if "openrouter.ai" in url:  # OpenRouter: JSON body with base64 audio
        payload = {
            "model": model or "openai/whisper-large-v3-turbo",
            "input_audio": {"data": base64.b64encode(wav).decode(), "format": "wav"},
        }
        if language:
            payload["language"] = language
        body, ctype = json.dumps(payload).encode(), "application/json"
    else:  # OpenAI-compatible: multipart upload
        fields = {"model": model or "whisper-1", "response_format": "json"}
        if language:
            fields["language"] = language
        body, ctype = _multipart(fields, "audio.wav", wav)
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": ctype, "X-OpenRouter-Title": "VoxPop"},
    )
    if key:
        req.add_header("Authorization", "Bearer " + key)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise TranscribeError(f"Server error {e.code}") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        raise TranscribeError("Server unreachable") from e
    try:
        return str(json.loads(raw).get("text", "")).strip()
    except ValueError:
        return raw.strip()  # some servers return plain text
