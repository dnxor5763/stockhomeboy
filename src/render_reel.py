"""슬라이드 이미지 → 릴스 영상 (ffmpeg). 내레이션(TTS) + 배경음악 믹스."""
from __future__ import annotations

import asyncio
import json
import logging
import subprocess
from pathlib import Path

from .music import get_music

log = logging.getLogger(__name__)
FPS = 30


def _dur(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


async def _tts_all(texts: list[str], voice: str, out_dir: Path) -> list[Path | None]:
    import edge_tts
    paths: list[Path | None] = []
    for i, t in enumerate(texts):
        if not t.strip():
            paths.append(None)
            continue
        p = out_dir / f"tts_{i:02d}.mp3"
        await edge_tts.Communicate(t, voice, rate="+8%").save(str(p))
        paths.append(p)
    return paths


def make_tts(texts: list[str], voice: str, out_dir: Path) -> list[Path | None] | None:
    try:
        return asyncio.run(_tts_all(texts, voice, out_dir))
    except Exception as e:  # noqa: BLE001
        log.warning("TTS 실패 → 음악만 사용: %s", e)
        return None


def build_reel(slides: list[Path], narrations: list[str], mood: str, rcfg: dict,
               out: Path, seed: int) -> Path:
    work = out.parent
    T = rcfg.get("transition_sec", 0.4)
    lo, hi = rcfg.get("min_slide_sec", 3.0), rcfg.get("max_slide_sec", 7.0)

    voices = make_tts(narrations, rcfg.get("tts_voice", "ko-KR-SunHiNeural"), work) if rcfg.get("tts") else None

    # 슬라이드 길이: 내레이션 길이 기준, 없으면 글자 수 기준
    durs = []
    for i, txt in enumerate(narrations):
        if voices and voices[i]:
            d = _dur(voices[i]) + 0.5 + T
        else:
            d = 2.2 + len(txt) * 0.06
        durs.append(round(min(hi, max(lo, d)), 2))
    durs[0] = max(durs[0], 2.5)
    starts, acc = [], 0.0
    for d in durs:
        starts.append(acc)
        acc += d - T
    total = acc + T

    music = get_music(total + 1, mood, seed, work / "bgm.wav")
    W, H = rcfg.get("width", 1080), rcfg.get("height", 1920)

    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for s in slides:  # 이미지 1프레임 → zoompan이 d초 분량 프레임 생성
        cmd += ["-i", str(s)]
    n = len(slides)
    cmd += ["-stream_loop", "-1", "-i", str(music)]
    music_idx = n
    voice_idx = []
    if voices:
        for v in voices:
            if v:
                voice_idx.append(len(voice_idx) + n + 1)
                cmd += ["-i", str(v)]

    fc = []
    for i, d in enumerate(durs):
        frames = int(d * FPS)
        zin = i % 2 == 0  # 짝수는 줌인, 홀수는 줌아웃 → 단조롭지 않게
        z = f"'min(1+0.06*on/{frames},1.06)'" if zin else f"'max(1.06-0.06*on/{frames},1.0)'"
        fc.append(f"[{i}:v]scale={W * 2}:{H * 2},zoompan=z={z}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                  f":d={frames}:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v{i}]")
    prev = "v0"
    for i in range(1, n):
        trans = ["fade", "slideleft", "smoothleft", "fadeblack"][(i + seed) % 4]
        off = round(starts[i], 3)
        fc.append(f"[{prev}][v{i}]xfade=transition={trans}:duration={T}:offset={off}[x{i}]")
        prev = f"x{i}"
    fc.append(f"[{prev}]trim=0:{total:.3f},setpts=PTS-STARTPTS[vout]")

    has_voice = bool(voices) and bool(voice_idx)
    vol = rcfg.get("music_volume", 0.22) if has_voice else rcfg.get("music_volume_no_tts", 0.6)
    fc.append(f"[{music_idx}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,volume={vol},"
              f"afade=t=in:d=0.4,afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5[bgm]")
    if has_voice:
        labels, k = [], 0
        for i, v in enumerate(voices):
            if not v:
                continue
            ms = int((starts[i] + 0.25) * 1000)
            fc.append(f"[{voice_idx[k]}:a]adelay={ms}|{ms},volume=1.6[vo{k}]")
            labels.append(f"[vo{k}]")
            k += 1
        fc.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0[voice]")
        fc.append("[bgm][voice]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    else:
        fc.append("[bgm]loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-profile:v", "high",
            "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)]
    log.info("ffmpeg 렌더링 (%.1fs, 슬라이드 %d장)", total, n)
    subprocess.run(cmd, check=True)
    return out
