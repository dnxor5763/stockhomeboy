"""배경음악.

1순위: assets/music/<mood>/*.mp3|wav  (직접 넣은 저작권 프리 음원: YouTube 오디오 보관함, Pixabay Music 등)
2순위: 즉석 작곡 — numpy로 매번 다른 로파이/일렉 비트를 합성 (저작권 걱정 없음)

mood: up(경쾌, 메이저) / down(긴장감, 마이너) / neutral(차분한 로파이)
"""
from __future__ import annotations

import random
import wave
from pathlib import Path

import numpy as np

SR = 44100
ROOT = Path(__file__).resolve().parent.parent

# 코드 진행 (반음 단위, 루트 기준)
PROGRESSIONS = {
    "up":      [[0, 4, 7, 11], [9, 12, 16, 19], [5, 9, 12, 16], [7, 11, 14, 17]],   # Imaj7-vi-IV-V
    "down":    [[0, 3, 7, 10], [8, 12, 15, 19], [3, 7, 10, 14], [10, 14, 17, 20]],  # i-VI-III-VII
    "neutral": [[2, 5, 9, 12], [7, 11, 14, 17], [0, 4, 7, 11], [9, 12, 16, 19]],   # ii-V-I-vi
}
STYLE = {
    "up":      {"bpm": (112, 124), "swing": 0.0,  "hat": 0.5},
    "down":    {"bpm": (88, 98),   "swing": 0.0,  "hat": 0.25},
    "neutral": {"bpm": (78, 88),   "swing": 0.12, "hat": 0.25},
}


def _hz(semi: float, base: float) -> float:
    return base * 2 ** (semi / 12)


def _lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    a = np.exp(-2 * np.pi * cutoff / SR)
    try:
        from scipy.signal import lfilter
        return lfilter([1 - a], [1, -a], x)
    except ImportError:
        y, acc = np.empty_like(x), 0.0
        for i, v in enumerate(x):
            acc = (1 - a) * v + a * acc
            y[i] = acc
        return y


def _add(buf: np.ndarray, pos: int, sample: np.ndarray, gain: float = 1.0) -> None:
    if pos >= len(buf):
        return
    e = min(len(buf), pos + len(sample))
    buf[pos:e] += sample[: e - pos] * gain


def _env(n: int, a: float, r: float) -> np.ndarray:
    t = np.arange(n) / SR
    att = np.clip(t / max(a, 1e-4), 0, 1)
    rel = np.exp(-t / max(r, 1e-4))
    return att * rel


def _pad(freqs, dur, rng) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for f in freqs:
        for det in (-0.12, 0.0, 0.12):  # 디튠으로 두껍게
            ff = f * 2 ** (det / 12)
            ph = rng.uniform(0, 2 * np.pi)
            out += np.sin(2 * np.pi * ff * t + ph) + 0.3 * np.sin(4 * np.pi * ff * t + ph)
    a = np.minimum(t / 0.25, 1) * np.minimum((dur - t) / 0.3, 1).clip(0, 1)
    return out * a / (len(freqs) * 3)


def _kick(n):
    t = np.arange(n) / SR
    f = 50 + 90 * np.exp(-t * 35)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)


def _snare(n, rng):
    t = np.arange(n) / SR
    return (rng.standard_normal(n) * 0.6 + np.sin(2 * np.pi * 190 * t) * 0.4) * np.exp(-t * 22)


def _hat(n, rng):
    t = np.arange(n) / SR
    x = rng.standard_normal(n)
    x = np.diff(x, prepend=0)  # 하이패스 느낌
    return x * np.exp(-t * 60) * 0.35


def synth(duration: float, mood: str, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    pr = random.Random(seed)
    mood = mood if mood in PROGRESSIONS else "neutral"
    st = STYLE[mood]
    bpm = pr.uniform(*st["bpm"])
    beat = 60 / bpm
    bar = beat * 4
    key = pr.choice([0, 2, 3, 5, 7, 8, 10])
    base = 220 * 2 ** ((key - 9) / 12)  # 루트 (A3 근처)
    prog = PROGRESSIONS[mood][:]
    if pr.random() < 0.5:
        prog = prog[1:] + prog[:1]

    total = int((duration + 1) * SR)
    mix = np.zeros(total)

    # 코드 패드 + 베이스 + 아르페지오
    t_bar, i = 0.0, 0
    while t_bar < duration + 1:
        chord = prog[i % len(prog)]
        s = int(t_bar * SR)
        p = _pad([_hz(c, base) for c in chord], bar, rng) * 0.22
        _add(mix, s, p)
        # 베이스: 1, 3박
        for b in (0, 2):
            bs = int((t_bar + b * beat) * SR)
            n = int(beat * 1.6 * SR)
            tt = np.arange(n) / SR
            f = _hz(chord[0] - 12, base)
            note = (np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(4 * np.pi * f * tt)) * _env(n, 0.01, 0.5) * 0.35
            _add(mix, bs, note)
        # 아르페지오 (8분음표)
        if mood != "down" or pr.random() < 0.6:
            for k in range(8):
                as_ = int((t_bar + k * beat / 2) * SR)
                n = int(beat / 2 * SR)
                tt = np.arange(n) / SR
                f = _hz(chord[(k * 3) % 4] + 12, base)
                note = np.sin(2 * np.pi * f * tt) * _env(n, 0.005, 0.18) * 0.09
                _add(mix, as_, note)
        t_bar += bar
        i += 1

    # 드럼 (첫 마디는 빼고 인트로 느낌)
    drums = np.zeros(total)
    k_n, s_n, h_n = int(0.5 * SR), int(0.25 * SR), int(0.08 * SR)
    kick, snare = _kick(k_n), _snare(s_n, rng)
    step, t = beat / 4, bar
    j = 0
    while t < duration + 1:
        sw = st["swing"] * step if j % 2 else 0
        pos = int((t + sw) * SR)
        sixteenth = j % 16

        def put(sample, gain):
            _add(drums, pos, sample, gain)

        if sixteenth in (0, 8) or (sixteenth == 10 and pr.random() < 0.3):
            put(kick, 0.9)
        if sixteenth in (4, 12):
            put(snare, 0.35)
        if sixteenth % 2 == 0 or pr.random() < st["hat"]:
            put(_hat(h_n, rng), 0.5 if sixteenth % 4 == 2 else 0.3)
        t += step
        j += 1

    # 사이드체인(킥에 맞춰 패드 살짝 눌림) 느낌
    mix = mix + drums
    if mood == "neutral":  # 로파이: 고역 깎고 바이닐 노이즈
        mix = _lowpass(mix, 3500)
        mix += rng.standard_normal(total) * 0.004
    mix = mix[: int(duration * SR)]
    fade = int(1.5 * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix[: int(0.3 * SR)] *= np.linspace(0, 1, int(0.3 * SR))
    peak = np.max(np.abs(mix)) or 1
    return (mix / peak * 0.89).astype(np.float32)


def write_wav(x: np.ndarray, path: Path) -> Path:
    data = (np.stack([x, x], axis=1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return path


def get_music(duration: float, mood: str, seed: int, out: Path) -> Path:
    lib = ROOT / "assets/music" / mood
    files = sorted([*lib.glob("*.mp3"), *lib.glob("*.wav"), *lib.glob("*.m4a")]) if lib.exists() else []
    if not files:  # 공용 폴더
        common = ROOT / "assets/music"
        files = sorted([*common.glob("*.mp3"), *common.glob("*.wav"), *common.glob("*.m4a")])
    if files:
        return random.Random(seed).choice(files)
    return write_wav(synth(duration, mood, seed), out)
