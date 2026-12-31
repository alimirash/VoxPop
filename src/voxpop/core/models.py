"""Installed TinyASR models, language metadata and selected language."""
from __future__ import annotations

import gzip
import os
import shutil
from pathlib import Path

from . import config

# Canonical languages supported by each TinyASR model pack.
MODEL_LANGUAGES: dict[str, list[str]] = {
    "am.tzf": ["am"],
    "ar.tzf": ["ar"],
    "be.tzf": ["be"],
    "bg-sr-hr-bs-sl-mk.tzf": ["bg", "sr", "hr", "bs", "sl", "mk"],
    "bn.tzf": ["bn"],
    "el.tzf": ["el"],
    "en-es-it-pt.tzf": ["en", "es", "it", "pt"],
    "en-fa.tzf": ["en", "fa"],
    "en-km.tzf": ["en", "km"],
    "en-ru-uk.tzf": ["en", "ru", "uk"],
    "fa.tzf": ["fa"],
    "fr-de.tzf": ["fr", "de"],
    "gu-bn-pa-si-or-as.tzf": ["gu", "bn", "pa", "si", "or", "as"],
    "he.tzf": ["he"],
    "hi-mr-ur.tzf": ["hi", "mr", "ur"],
    "hu-fi-et.tzf": ["hu", "fi", "et"],
    "id-ms.tzf": ["id", "ms"],
    "ja.tzf": ["ja"],
    "ka-hy.tzf": ["ka", "hy"],
    "kk-ky.tzf": ["kk", "ky"],
    "ko.tzf": ["ko"],
    "ku.tzf": ["ku"],
    "lt-lv.tzf": ["lt", "lv"],
    "mn.tzf": ["mn"],
    "my.tzf": ["my"],
    "nl-sv-no-da-is-af.tzf": ["nl", "sv", "no", "da", "is", "af"],
    "pl-cs-sk.tzf": ["pl", "cs", "sk"],
    "ro-sq.tzf": ["ro", "sq"],
    "ta-te-kn-ml.tzf": ["ta", "te", "kn", "ml"],
    "tg.tzf": ["tg"],
    "th-lo.tzf": ["th", "lo"],
    "tk.tzf": ["tk"],
    "tr-az.tzf": ["tr", "az"],
    "tt-ba.tzf": ["tt", "ba"],
    "uz.tzf": ["uz"],
    "vi.tzf": ["vi"],
    "yue.tzf": ["yue"],
    "zh.tzf": ["zh"],
}

# Preferred model for a language code (keeps the existing defaults: fa, en, tr).
LANG_MODELS: dict[str, str] = {
    "fa": "fa.tzf",
    "en": "en-es-it-pt.tzf",
    "es": "en-es-it-pt.tzf",
    "it": "en-es-it-pt.tzf",
    "pt": "en-es-it-pt.tzf",
    "tr": "tr-az.tzf",
    "az": "tr-az.tzf",
    "am": "am.tzf",
    "ar": "ar.tzf",
    "be": "be.tzf",
    "bg": "bg-sr-hr-bs-sl-mk.tzf",
    "sr": "bg-sr-hr-bs-sl-mk.tzf",
    "hr": "bg-sr-hr-bs-sl-mk.tzf",
    "bs": "bg-sr-hr-bs-sl-mk.tzf",
    "sl": "bg-sr-hr-bs-sl-mk.tzf",
    "mk": "bg-sr-hr-bs-sl-mk.tzf",
    "bn": "bn.tzf",
    "el": "el.tzf",
    "fr": "fr-de.tzf",
    "de": "fr-de.tzf",
    "km": "en-km.tzf",
    "ru": "en-ru-uk.tzf",
    "uk": "en-ru-uk.tzf",
    "gu": "gu-bn-pa-si-or-as.tzf",
    "pa": "gu-bn-pa-si-or-as.tzf",
    "si": "gu-bn-pa-si-or-as.tzf",
    "or": "gu-bn-pa-si-or-as.tzf",
    "as": "gu-bn-pa-si-or-as.tzf",
    "he": "he.tzf",
    "hi": "hi-mr-ur.tzf",
    "mr": "hi-mr-ur.tzf",
    "ur": "hi-mr-ur.tzf",
    "hu": "hu-fi-et.tzf",
    "fi": "hu-fi-et.tzf",
    "et": "hu-fi-et.tzf",
    "id": "id-ms.tzf",
    "ms": "id-ms.tzf",
    "ja": "ja.tzf",
    "ka": "ka-hy.tzf",
    "hy": "ka-hy.tzf",
    "kk": "kk-ky.tzf",
    "ky": "kk-ky.tzf",
    "ko": "ko.tzf",
    "ku": "ku.tzf",
    "lt": "lt-lv.tzf",
    "lv": "lt-lv.tzf",
    "mn": "mn.tzf",
    "my": "my.tzf",
    "nl": "nl-sv-no-da-is-af.tzf",
    "sv": "nl-sv-no-da-is-af.tzf",
    "no": "nl-sv-no-da-is-af.tzf",
    "da": "nl-sv-no-da-is-af.tzf",
    "is": "nl-sv-no-da-is-af.tzf",
    "af": "nl-sv-no-da-is-af.tzf",
    "pl": "pl-cs-sk.tzf",
    "cs": "pl-cs-sk.tzf",
    "sk": "pl-cs-sk.tzf",
    "ro": "ro-sq.tzf",
    "sq": "ro-sq.tzf",
    "ta": "ta-te-kn-ml.tzf",
    "te": "ta-te-kn-ml.tzf",
    "kn": "ta-te-kn-ml.tzf",
    "ml": "ta-te-kn-ml.tzf",
    "tg": "tg.tzf",
    "th": "th-lo.tzf",
    "lo": "th-lo.tzf",
    "tk": "tk.tzf",
    "tt": "tt-ba.tzf",
    "ba": "tt-ba.tzf",
    "uz": "uz.tzf",
    "vi": "vi.tzf",
    "yue": "yue.tzf",
    "zh": "zh.tzf",
}

NAMES = {
    "af": "Afrikaans", "am": "Amharic", "ar": "Arabic", "as": "Assamese",
    "az": "Azərbaycanca", "ba": "Bashkir", "be": "Belarusian",
    "bg": "Bulgarian", "bn": "Bengali", "bs": "Bosnian", "cs": "Czech",
    "da": "Danish", "de": "German", "el": "Greek", "en": "English",
    "es": "Español", "et": "Estonian", "fa": "فارسی", "fi": "Finnish",
    "fr": "French", "gu": "Gujarati", "he": "Hebrew", "hi": "Hindi",
    "hr": "Croatian", "hu": "Hungarian", "hy": "Armenian", "id": "Indonesian",
    "is": "Icelandic", "it": "Italiano", "ja": "Japanese", "ka": "Georgian",
    "kk": "Kazakh", "km": "Khmer", "kn": "Kannada", "ko": "Korean",
    "ku": "Kurdish", "ky": "Kyrgyz", "lo": "Lao", "lt": "Lithuanian",
    "lv": "Latvian", "mk": "Macedonian", "ml": "Malayalam", "mn": "Mongolian",
    "mr": "Marathi", "ms": "Malay", "my": "Burmese", "nl": "Dutch",
    "no": "Norwegian", "or": "Odia", "pa": "Punjabi", "pl": "Polish",
    "pt": "Português", "ro": "Romanian", "ru": "Russian", "si": "Sinhala",
    "sk": "Slovak", "sl": "Slovenian", "sq": "Albanian", "sr": "Serbian",
    "sv": "Swedish", "ta": "Tamil", "te": "Telugu", "tg": "Tajik",
    "th": "Thai", "tk": "Turkmen", "tr": "Türkçe", "tt": "Tatar",
    "uk": "Ukrainian", "ur": "Urdu", "uz": "Uzbek", "vi": "Vietnamese",
    "yue": "Cantonese", "zh": "Chinese",
}

MODELS_DIR = Path(
    os.environ.get("VOXPOP_TINYASR_MODELS") or config.APP_DIR / "models"
)
ENV_FILE = config.ENV_FILE
KEY = "VOXPOP_LANGUAGE"


def installed() -> dict[str, list[str]]:
    """{model file name: [language codes]}; unknown files use the stem as code."""
    return {
        p.name: list(MODEL_LANGUAGES.get(p.name, [p.stem]))
        for p in sorted(MODELS_DIR.glob("*.tzf"))
    }


def add(source: str | os.PathLike) -> Path:
    """Copy a .tzf or decompress a .tzf.gz into the models directory atomically."""
    src = Path(source)
    if not src.is_file():
        raise FileNotFoundError(f"model file not found: {src}")
    name = src.name.removesuffix(".gz")
    if not name.endswith(".tzf"):
        raise ValueError("expected a .tzf or .tzf.gz file")
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = MODELS_DIR / f".{name}.tmp-{os.getpid()}"
    opener = gzip.open if src.suffix == ".gz" else open
    try:
        with opener(src, "rb") as fin, open(tmp, "wb") as fout:
            shutil.copyfileobj(fin, fout)
        tmp.replace(MODELS_DIR / name)
    finally:
        tmp.unlink(missing_ok=True)
    return MODELS_DIR / name


def remove(name: str, models_dir: str | os.PathLike | None = None) -> bool:
    """Delete an installed model file; return True if it existed."""
    base = Path(name).name
    if not base.endswith(".tzf"):
        return False
    root = Path(models_dir) if models_dir is not None else MODELS_DIR
    try:
        (root / base).unlink()
        return True
    except FileNotFoundError:
        return False


def get_language() -> str:
    """Read VOXPOP_LANGUAGE from the env file (default: fa)."""
    code = config.env_value(KEY, "", path=ENV_FILE).strip().lower()
    return code or "fa"


def set_language(code: str) -> None:
    """Set VOXPOP_LANGUAGE without touching any other env line."""
    code = code.strip().lower()
    if not code:
        raise ValueError("empty language code")
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    out: list[str] = []
    replaced = False
    for line in lines:
        key, sep, _ = line.partition("=")
        if sep and key.strip() == KEY:
            if not replaced:
                out.append(f"{KEY}={code}")
                replaced = True
        else:
            out.append(line)
    if not replaced:
        out.append(f"{KEY}={code}")
    ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
    ENV_FILE.write_text("\n".join(out) + "\n", encoding="utf-8")
    try:
        os.chmod(ENV_FILE, 0o600)
    except OSError:
        pass
