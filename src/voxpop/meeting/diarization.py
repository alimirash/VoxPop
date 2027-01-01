"""Small local speaker clusterer for meeting utterances.

This is deliberately not voice enrolment: clusters exist only in one meeting's
process and are never stored as a global voiceprint.  Features are computed
from at most three seconds per utterance and released immediately.  The
lightweight MFCC model has no extra runtime dependency; it is a conservative
first implementation, not a claim of meeting-grade diarization.
"""
from __future__ import annotations

import math

import numpy as np

SAMPLE_RATE = 16000
MAX_SECONDS = 3.0
CLUSTER_DISTANCE = 0.28
MAX_SPEAKERS = 16


def _mel_filterbank(count: int = 24, bands: int = 26) -> np.ndarray:
    def hz_to_mel(hz):
        return 2595.0 * math.log10(1.0 + hz / 700.0)

    def mel_to_hz(mel):
        return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)

    low, high = hz_to_mel(80.0), hz_to_mel(7600.0)
    points = np.linspace(low, high, bands + 2)
    bins = np.floor((count + 1) * np.array([mel_to_hz(p) for p in points]) / SAMPLE_RATE).astype(int)
    filters = np.zeros((bands, count // 2 + 1), dtype=np.float32)
    for band in range(1, bands + 1):
        left, center, right = bins[band - 1], bins[band], bins[band + 1]
        if center <= left:
            center = left + 1
        if right <= center:
            right = center + 1
        for k in range(max(0, left), min(count // 2 + 1, right)):
            if k < center:
                filters[band - 1, k] = (k - left) / max(1, center - left)
            else:
                filters[band - 1, k] = (right - k) / max(1, right - center)
    return filters


_FILTERS = _mel_filterbank(512, 26)
_DCT = np.cos(np.pi / 26 * np.outer(np.arange(12), np.arange(26) + 0.5)).astype(np.float32)


def speaker_feature(samples: np.ndarray) -> np.ndarray | None:
    """Return a compact spectral mean/std feature, or None for silence."""
    mono = np.asarray(samples, dtype=np.float32)[: int(SAMPLE_RATE * MAX_SECONDS)]
    if mono.size < 400:
        return None
    if float(np.sqrt(np.mean(mono * mono))) < 0.008:
        return None
    # 25 ms frames with 10 ms hop; a 2-frame stride halves FFT work while
    # retaining ample frames for a stable utterance average.
    frame, hop, count = 400, 160, 512
    windows = np.lib.stride_tricks.sliding_window_view(mono, frame)[::hop * 2]
    if windows.shape[0] == 0:
        return None
    windowed = windows * np.hanning(frame).astype(np.float32)
    power = np.abs(np.fft.rfft(windowed, n=count, axis=1)) ** 2
    mel = np.log(np.maximum(power @ _FILTERS.T, 1e-9))
    mfcc = mel @ _DCT.T
    # Energy weighting emphasizes actual voiced frames without a separate VAD
    # pass.  All temporary frames die with this function's return.
    energy = np.log(np.maximum(np.mean(windows * windows, axis=1), 1e-9))
    weights = np.exp(energy - np.max(energy))
    weights /= max(1e-9, float(np.sum(weights)))
    mean = np.sum(mfcc * weights[:, None], axis=0)
    variance = np.sum((mfcc - mean) ** 2 * weights[:, None], axis=0)
    feature = np.concatenate((mean, np.sqrt(np.maximum(variance, 0.0))))
    norm = float(np.linalg.norm(feature))
    return (feature / norm).astype(np.float32) if norm > 1e-6 else None


class SpeakerClusterer:
    """Online nearest-centroid clustering bounded to a small centroid table."""

    def __init__(self):
        self.centroids: list[np.ndarray] = []
        self.counts: list[int] = []

    def assign(self, samples: np.ndarray) -> int | None:
        feature = speaker_feature(samples)
        if feature is None:
            return None
        if not self.centroids:
            self.centroids.append(feature)
            self.counts.append(1)
            return 0
        matrix = np.stack(self.centroids)
        distances = 1.0 - matrix @ feature
        best = int(np.argmin(distances))
        if distances[best] <= CLUSTER_DISTANCE or len(self.centroids) >= MAX_SPEAKERS:
            count = self.counts[best]
            self.centroids[best] = ((self.centroids[best] * count + feature) / (count + 1)).astype(np.float32)
            self.centroids[best] /= max(1e-6, float(np.linalg.norm(self.centroids[best])))
            self.counts[best] = count + 1
            return best
        self.centroids.append(feature)
        self.counts.append(1)
        return len(self.centroids) - 1
