"""OpenAI-compatible /v1/audio/transcriptions client (stdlib only)."""
import base64
import json
import os
from pathlib import Path
import urllib.error
import urllib.request
import uuid


class TranscribeError(Exception):
    pass


def _env(name: str, default: str = "") -> str:
    """Env var, falling back to ~/.config/voxpop/env (KEY=VALUE lines) so no re-login is needed."""
    if os.environ.get(name):
        return os.environ[name]
    path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "voxpop" / "env"
    try:
        for line in path.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip() == name and v.strip():
                return v.strip().strip("\"'")
    except OSError:
        pass
    return default


def _multipart(fields: dict, filename: str, wav: bytes):
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                  f'Content-Type: audio/wav\r\n\r\n').encode() + wav + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def transcribe(wav: bytes, url: str, timeout: float = 120) -> str:
    key, language = _env("VOXPOP_API_KEY"), _env("VOXPOP_LANGUAGE")
    if "openrouter.ai" in url:  # OpenRouter: JSON body with base64 audio
        payload = {"model": _env("VOXPOP_MODEL", "openai/whisper-large-v3-turbo"),
                   "input_audio": {"data": base64.b64encode(wav).decode(), "format": "wav"}}
        if language:
            payload["language"] = language
        body, ctype = json.dumps(payload).encode(), "application/json"
    else:  # OpenAI-compatible: multipart upload
        fields = {"model": _env("VOXPOP_MODEL", "whisper-1"), "response_format": "json"}
        if language:
            fields["language"] = language
        body, ctype = _multipart(fields, "audio.wav", wav)
    req = urllib.request.Request(url, data=body, headers={"Content-Type": ctype, "X-OpenRouter-Title": "VoxPop"})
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
