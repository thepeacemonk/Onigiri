"""Shared, ordered catalog and on-demand synthesizer for Pomodoro tone pairs."""

from __future__ import annotations

from array import array
import math
import os
import sys
import tempfile
import wave
from typing import Dict, Optional

# Existing keys stay valid so saved Start/End choices are not reset.
# Family id, display name, start key, end key.
TONE_PAIRS = (
    ("soft_bell", "Soft Bell", "soft_start", "soft_bell"),
    ("classic_chime", "Classic Chime", "classic_chime_start", "classic_chime"),
    ("bamboo", "Bamboo", "bamboo_start", "bamboo_end"),
    ("glass", "Glass", "glass_start", "glass_end"),
    ("digital", "Digital", "digital_start", "digital_end"),
    ("warm_keys", "Warm Keys", "warm_keys_start", "warm_keys_end"),
    ("singing_bowl", "Singing Bowl", "singing_bowl_start", "singing_bowl_end"),
)

BUILTIN_SOUNDS = {
    sound_key: f"pomodoro_{family}_{event}.wav"
    for family, _label, start_key, end_key in TONE_PAIRS
    for event, sound_key in (("start", start_key), ("end", end_key))
}

_SOUND_SPECS = {
    sound_key: (family, event)
    for family, _label, start_key, end_key in TONE_PAIRS
    for event, sound_key in (("start", start_key), ("end", end_key))
}

# 22.05 kHz cleanly reproduces every partial (max ~6.6 kHz) at half the CPU/temp size.
_SAMPLE_RATE = 22050

# Fundamental frequency, note length, spacing, attack, partials.
_INSTRUMENTS = {
    "soft_bell": (659.25, 0.90, 0.22, 0.009, ((1, 1), (2.76, 0.12), (4.07, 0.04))),
    "classic_chime": (783.99, 0.95, 0.20, 0.005, ((1, 1), (2, 0.28), (3, 0.10))),
    "bamboo": (392.00, 0.34, 0.17, 0.003, ((1, 1), (2.71, 0.35), (5.1, 0.12))),
    "glass": (1046.50, 0.70, 0.20, 0.004, ((1, 1), (2.32, 0.24), (4.25, 0.09))),
    "digital": (523.25, 0.26, 0.19, 0.024, ((1, 1), (2, 0.08))),
    "warm_keys": (329.63, 0.80, 0.24, 0.018, ((1, 1), (2, 0.25), (3, 0.08))),
    "singing_bowl": (220.00, 1.70, 0.36, 0.028, ((1, 1), (2.71, 0.30), (5.4, 0.06))),
}

_GENERATED_PATHS: Dict[str, str] = {}


def _render_tone_pcm(family: str, event: str) -> bytes:
    """Synthesize three softly enveloped notes as 16-bit mono PCM."""
    base, length, spacing, attack, partials = _INSTRUMENTS[family]
    semitones = (0, 4, 7) if event == "start" else (7, 4, 0)
    sr = _SAMPLE_RATE
    inv_sr = 1.0 / sr
    total_samples = math.ceil((length + 2 * spacing + 0.06) * sr)
    samples = [0.0] * total_samples
    note_samples = round(length * sr)
    inv_attack = -1.0 / attack
    inv_decay = -5.0 / length
    two_pi = 2.0 * math.pi
    exp = math.exp
    sin = math.sin

    # Precompute note envelope once (identical for all 3 notes in the motif).
    env = [0.0] * note_samples
    fade_start = length - 0.04
    for i in range(note_samples):
        t = i * inv_sr
        e = (1.0 - exp(t * inv_attack)) * exp(t * inv_decay)
        if t > fade_start:
            e *= max(0.0, (length - t) * 25.0)
        env[i] = e

    for note_index, semitone in enumerate(semitones):
        freq = base * (2.0 ** (semitone / 12.0))
        offset = round((0.025 + note_index * spacing) * sr)
        prepared_partials = [
            (two_pi * freq * ratio, amp, -(ratio - 1.0) * 1.5 / length)
            for ratio, amp in partials
        ]
        for i in range(note_samples):
            t = i * inv_sr
            val = 0.0
            for omega, amp, p_decay in prepared_partials:
                val += amp * exp(t * p_decay) * sin(omega * t)
            samples[offset + i] += val * env[i]

    peak = max((abs(v) for v in samples), default=1.0) or 1.0
    rms = math.sqrt(sum(v * v for v in samples) / total_samples) or 1.0
    gain = min(0.10 / rms, 0.50 / peak) * 32767.0
    pcm = array("h", (max(-32768, min(32767, round(v * gain))) for v in samples))
    if sys.byteorder != "little":
        pcm.byteswap()
    return pcm.tobytes()


def ensure_builtin_sound_path(sound_key: str) -> Optional[str]:
    """Return a cached WAV file path for *sound_key*, synthesizing it on first use."""
    cached = _GENERATED_PATHS.get(sound_key)
    if cached and os.path.isfile(cached):
        return cached
    spec = _SOUND_SPECS.get(sound_key)
    filename = BUILTIN_SOUNDS.get(sound_key)
    if not spec or not filename:
        return None
    cache_dir = os.path.join(tempfile.gettempdir(), "onigiri_pomodoro_tones_v2")
    os.makedirs(cache_dir, exist_ok=True)
    target = os.path.join(cache_dir, filename)
    if os.path.isfile(target) and os.path.getsize(target) > 44:
        _GENERATED_PATHS[sound_key] = target
        return target
    tmp = f"{target}.{os.getpid()}.tmp"
    try:
        frames = _render_tone_pcm(*spec)
        with wave.open(tmp, "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(_SAMPLE_RATE)
            audio.writeframes(frames)
        os.replace(tmp, target)
        _GENERATED_PATHS[sound_key] = target
        return target
    except Exception:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return None
