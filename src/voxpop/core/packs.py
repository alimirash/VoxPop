"""Pinned TinyASR model-pack catalog and verified downloads (stdlib only).

Every pack comes from the official TelegramMessenger/TinyASR Hugging Face
repository at one pinned commit. The compressed archive is checked against a
SHA-256 digest before it is decompressed and installed atomically.
"""
from __future__ import annotations

import gzip
import hashlib
import os
import shutil
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .. import __version__
from . import models

REPOSITORY = "TelegramMessenger/TinyASR"
PINNED_REVISION = "0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239"
BASE_URL = (
    f"https://huggingface.co/{REPOSITORY}/resolve/{PINNED_REVISION}/models"
)


class DownloadError(RuntimeError):
    """Base class for model-pack download failures."""


class ChecksumError(DownloadError):
    """The downloaded archive did not match the pinned SHA-256 digest."""


class DownloadCancelled(DownloadError):
    """The user cancelled the download."""


@dataclass(frozen=True)
class Pack:
    name: str                 # archive name, e.g. "fa.tzf.gz"
    file: str                 # installed name, e.g. "fa.tzf"
    sha256: str               # SHA-256 of the compressed archive
    size: int                 # compressed archive size in bytes
    languages: tuple[str, ...]
    kind: str = "language"    # "language" or "vad"

    @property
    def url(self) -> str:
        return f"{BASE_URL}/{self.name}"


def _p(name: str, sha256: str, size: int, langs: tuple[str, ...], kind: str = "language") -> Pack:
    final = name[:-3]  # strip .gz
    return Pack(name=name, file=final, sha256=sha256, size=size, languages=langs, kind=kind)


VAD_PACK = _p(
    "silero_vad.onnx.gz",
    "4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13",
    1936861,
    (),
    kind="vad",
)

# Display order: Persian, English (multi), Turkish/Azerbaijani first, then alphabetical.
PACKS: tuple[Pack, ...] = (
    _p(
        "fa.tzf.gz",
        "88dce8f9af55e337f325834222808017fe5764a35e5a8ac52375b4779808e71f",
        35815690,
        ("fa",),
    ),
    _p(
        "en-es-it-pt.tzf.gz",
        "7f2dcfcf16abd076769291aff538afa48ae08697c1ec69b90c7b9896f28b2e20",
        32201841,
        ("en", "es", "it", "pt"),
    ),
    _p(
        "tr-az.tzf.gz",
        "8c24de3262e4615cb0734a32be7ebf9e48eaddf60d9a9bfd4f95d16bb0691a78",
        31313496,
        ("tr", "az"),
    ),
    _p(
        "am.tzf.gz",
        "51a75b6df8bdc1b1d220015c5a9849499dfe63b8e1c59b7e9d4fa5777f6bb827",
        36730123,
        ("am",),
    ),
    _p(
        "ar.tzf.gz",
        "ab77dcb6a17fd2b4b0d0ecf1534f6b1147ab28dbabcd6e5a4c4340bdd5eeb4e3",
        31288180,
        ("ar",),
    ),
    _p(
        "be.tzf.gz",
        "550c75a2e67f7d9a8f9a294a30d174ea3d4e6823035ce7905581f034c406f744",
        36771925,
        ("be",),
    ),
    _p(
        "bg-sr-hr-bs-sl-mk.tzf.gz",
        "5a0818f88129b4ca15a6e5684901329a056661d9b8b8025d69ac8bb242d9d189",
        36792910,
        ("bg", "sr", "hr", "bs", "sl", "mk"),
    ),
    _p(
        "bn.tzf.gz",
        "acf676cdf33b97072f83224a5af7af105f1a4d86d7e448b6a4afc5d387cba791",
        35834382,
        ("bn",),
    ),
    _p(
        "el.tzf.gz",
        "d3f8672c1908d2bcc34c92ee33b32ea89deea0c0e94559b923d5b4a7f3cc2361",
        35845004,
        ("el",),
    ),
    _p(
        "en-fa.tzf.gz",
        "026ec5da9f9eede7619f2c18e1fe2766a389dd6368f998572d2edc7cb9e36411",
        30111631,
        ("en", "fa"),
    ),
    _p(
        "en-km.tzf.gz",
        "3c967ecf85208ef859f8610084df306b844f01a82f072aeda1413f960774d590",
        30127841,
        ("en", "km"),
    ),
    _p(
        "en-ru-uk.tzf.gz",
        "5215d4e6c90b9c119f1267862d83833ba5b6ea9c28c5df4ebefe4265e26f2f53",
        33400935,
        ("en", "ru", "uk"),
    ),
    _p(
        "fr-de.tzf.gz",
        "bad824503ae2250abab9004e36e863746e540209e01200a2294314e185a6b226",
        32274593,
        ("fr", "de"),
    ),
    _p(
        "gu-bn-pa-si-or-as.tzf.gz",
        "5199fb8981ed019731d7baa1b078043607814b9c10ee76f0ef741a4583d9c83d",
        38290793,
        ("gu", "bn", "pa", "si", "or", "as"),
    ),
    _p(
        "he.tzf.gz",
        "dcda824d137c690816796803af6dfccaab82beb3a1d9387e446803b12aa2d365",
        37799563,
        ("he",),
    ),
    _p(
        "hi-mr-ur.tzf.gz",
        "e3e961db0dfb0fc7508b70015280a1e7aae97d5a458840ca08b7d475e59a94ed",
        31845582,
        ("hi", "mr", "ur"),
    ),
    _p(
        "hu-fi-et.tzf.gz",
        "1a9748a89206e1dd0d34111d36e9c26e6ce81118da9258287601adcaaebca353",
        37774766,
        ("hu", "fi", "et"),
    ),
    _p(
        "id-ms.tzf.gz",
        "5f4dc3a9a59b4ffbac3dfcef3cbd487c1859cb3967f38c1400e7a85230ae7eac",
        31307736,
        ("id", "ms"),
    ),
    _p(
        "ja.tzf.gz",
        "a45ae9ceefd835f445129186d305162ee40a2c7603b2c8bd762e4a51cbb303d7",
        38764152,
        ("ja",),
    ),
    _p(
        "ka-hy.tzf.gz",
        "28977ea8f4dae34968e1bc8f717dc8c34773fdbad97e5991c4fa369e22e5d73b",
        36813389,
        ("ka", "hy"),
    ),
    _p(
        "kk-ky.tzf.gz",
        "9af0bc3bb49824d7c5e02a9f81118b19d5d8984af75479a8ab18e8e0ccc7bd12",
        37766858,
        ("kk", "ky"),
    ),
    _p(
        "ko.tzf.gz",
        "90628502ceb88b0d06f7d47a0d01f2a2c5be7ff5df940050c8a58837396a24f0",
        37771646,
        ("ko",),
    ),
    _p(
        "ku.tzf.gz",
        "142e1985f19571e75761fecd7d40d27d67f6c21090e4245cdebbb28205b08ae8",
        36787158,
        ("ku",),
    ),
    _p(
        "lt-lv.tzf.gz",
        "908d833e27a77289c20ff114b9567e45836d33eb7b79af037df649906b7d6991",
        36807639,
        ("lt", "lv"),
    ),
    _p(
        "mn.tzf.gz",
        "4ad0c074a4996f2e7de27a96504b5967fb53dc218b1c701c7c7b34d87f50f295",
        36715471,
        ("mn",),
    ),
    _p(
        "my.tzf.gz",
        "d0deec7b8c745e5f66424c3b98e745d300b0c5f881372a040216dfcbdffda7ce",
        35838550,
        ("my",),
    ),
    _p(
        "nl-sv-no-da-is-af.tzf.gz",
        "f3953e13b986071c11fc333ae6d9ca973fc0a67e9364fb5203e4ac7082e8d234",
        38278216,
        ("nl", "sv", "no", "da", "is", "af"),
    ),
    _p(
        "pl-cs-sk.tzf.gz",
        "66ecf9a7b787e9dc77e8b1eb56357e38f309101ea8c531825b34961f8da891fd",
        31813763,
        ("pl", "cs", "sk"),
    ),
    _p(
        "ro-sq.tzf.gz",
        "3ded1e7a2330cf38ebabbf1521d90f91ab6f3c32fbf01be009910fc190546d91",
        36809390,
        ("ro", "sq"),
    ),
    _p(
        "ta-te-kn-ml.tzf.gz",
        "650a602c38c3472f0edc7aed79419fa059dc1b8887dc2e49e2333503add04853",
        38749394,
        ("ta", "te", "kn", "ml"),
    ),
    _p(
        "tg.tzf.gz",
        "362f72d70df36b7c7dfeb78b440165d2c3035468dcb39eed0997aa371ebe2f69",
        36742394,
        ("tg",),
    ),
    _p(
        "th-lo.tzf.gz",
        "0293cfe94a3a344c308365e348570427d6436f7bcc737da961d69eedc4c2b7d8",
        36804870,
        ("th", "lo"),
    ),
    _p(
        "tk.tzf.gz",
        "17c8a03f92f6a80f3d20536fea81b685b8fe801f7b2226c767cf0f27fb27c967",
        36778359,
        ("tk",),
    ),
    _p(
        "tt-ba.tzf.gz",
        "3417ec872ce7cd9fff0935534a01d788d05b66d5c3e1b6c84f2b46d020442052",
        37754681,
        ("tt", "ba"),
    ),
    _p(
        "uz.tzf.gz",
        "28593eb4d94907077162a508c3953913e25ee1ae7e1c49888812e86e4a955546",
        34192838,
        ("uz",),
    ),
    _p(
        "vi.tzf.gz",
        "57435cb0ccc03aabd571b15fe550dcb5474f7abc75d4e7f541aaa7d5cf6d25fe",
        36794068,
        ("vi",),
    ),
    _p(
        "yue.tzf.gz",
        "8e7cce5aed5c546930259bb7f0eb5073b72194c2a403775b5b30e00c32fec29e",
        39728127,
        ("yue",),
    ),
    _p(
        "zh.tzf.gz",
        "533cd1ccf30fc6f4e0308dfa81f80f0323bacc51a927c1850a24e7a8e176bb59",
        37248428,
        ("zh",),
    ),
)

PACKS_BY_NAME: dict[str, Pack] = {p.name: p for p in PACKS}
ALL_PACKS: dict[str, Pack] = {**PACKS_BY_NAME, VAD_PACK.name: VAD_PACK}


def installed_file(pack: Pack, models_dir: str | os.PathLike | None = None) -> Path:
    root = Path(models_dir) if models_dir is not None else models.MODELS_DIR
    return root / pack.file


def is_installed(name: str, models_dir: str | os.PathLike | None = None) -> bool:
    pack = ALL_PACKS[name]
    return installed_file(pack, models_dir).is_file()


def pack_for_language(code: str) -> Pack | None:
    model = models.LANG_MODELS.get((code or "").strip().lower())
    if not model:
        return None
    for pack in PACKS:
        if pack.file == model:
            return pack
    return None


def _open_url(url: str, timeout: float = 60):
    request = urllib.request.Request(url, headers={"User-Agent": f"VoxPop/{__version__}"})
    return urllib.request.urlopen(request, timeout=timeout)


def download_pack(
    name: str,
    models_dir: str | os.PathLike | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancel: threading.Event | None = None,
    base_url: str | None = None,
    timeout: float = 60,
) -> Path:
    """Download, verify, decompress and atomically install one model pack.

    `base_url` exists for tests; production always uses the pinned Hugging Face
    revision above.
    """
    pack = ALL_PACKS.get(name)
    if pack is None:
        raise KeyError(f"unknown model pack: {name}")
    root = Path(models_dir) if models_dir is not None else models.MODELS_DIR
    root.mkdir(parents=True, exist_ok=True)
    url = f"{(base_url or BASE_URL).rstrip('/')}/{pack.name}"
    tag = f"{os.getpid()}-{threading.get_ident()}"
    archive_tmp = root / f".{pack.name}.part-{tag}"
    final_tmp = root / f".{pack.file}.part-{tag}"
    digest = hashlib.sha256()
    received = 0
    try:
        if progress:
            progress(0, pack.size)
        try:
            response = _open_url(url, timeout=timeout)
        except (urllib.error.URLError, OSError) as exc:
            raise DownloadError(f"Could not reach the model repository: {exc}") from exc
        try:
            with response, open(archive_tmp, "wb") as out:
                while True:
                    if cancel is not None and cancel.is_set():
                        raise DownloadCancelled("Download cancelled")
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
                    digest.update(chunk)
                    received += len(chunk)
                    if progress:
                        progress(min(received, pack.size), pack.size)
        except DownloadError:
            raise
        except OSError as exc:
            raise DownloadError(f"Download failed: {exc}") from exc
        if digest.hexdigest() != pack.sha256:
            raise ChecksumError(
                f"SHA-256 mismatch for {pack.name}: expected {pack.sha256}, "
                f"got {digest.hexdigest()}"
            )
        try:
            with gzip.open(archive_tmp, "rb") as src, open(final_tmp, "wb") as dst:
                shutil.copyfileobj(src, dst)
            final_tmp.replace(root / pack.file)
        except (OSError, EOFError) as exc:
            raise DownloadError(f"Could not install {pack.file}: {exc}") from exc
        if progress:
            progress(pack.size, pack.size)
        return root / pack.file
    finally:
        archive_tmp.unlink(missing_ok=True)
        final_tmp.unlink(missing_ok=True)


def remove_pack(name: str, models_dir: str | os.PathLike | None = None) -> bool:
    """Remove an installed language pack file. Returns True if it existed."""
    pack = ALL_PACKS.get(name)
    if pack is None or pack.kind != "language":
        return False
    return models.remove(pack.file, models_dir=models_dir)
