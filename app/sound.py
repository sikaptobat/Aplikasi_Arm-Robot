"""Spoken countdown + shutter sound.

Speaks the countdown numbers with the system text-to-speech voice (an
Indonesian voice if one is installed, otherwise English) and plays a short
shutter click at CAPTURE. Everything degrades silently if audio is missing."""
from __future__ import annotations

import math
import struct
import tempfile
import wave
from pathlib import Path

from PySide6.QtCore import QObject, QUrl

# Exclamation marks make the voice sound upbeat; "Cheese!" is said at the shot.
WORDS = {
    "id": {5: "Lima!", 4: "Empat!", 3: "Tiga!", 2: "Dua!", 1: "Satu!"},
    "en": {5: "Five!", 4: "Four!", 3: "Three!", 2: "Two!", 1: "One!"},
}
SHOT_WORD = "Cheese!"


def _is_female(voice) -> bool:
    from PySide6.QtTextToSpeech import QVoice
    return voice.gender() == QVoice.Gender.Female


def pick_voice(voices):
    """Prefer an Indonesian female voice, then English female, then anything."""
    def loc(v):
        return v.locale().name().lower()
    for lang in ("id", "en"):
        for v in voices:
            if loc(v).startswith(lang) and _is_female(v):
                return v, lang
    for lang in ("id", "en"):
        for v in voices:
            if loc(v).startswith(lang):
                return v, lang
    return (voices[0], "en") if voices else (None, "en")


def _make_click(path: Path) -> None:
    """A short 'shutter' burst: two quick decaying tones."""
    rate = 22050
    frames = bytearray()
    for start, freq, dur in ((0.0, 1800, 0.05), (0.07, 900, 0.09)):
        n0 = int(start * rate)
        n = int(dur * rate)
        while len(frames) < 2 * (n0 + n):
            frames += b"\x00\x00"
        for i in range(n):
            v = int(20000 * math.exp(-6 * i / n) * math.sin(2 * math.pi * freq * i / rate))
            struct.pack_into("<h", frames, 2 * (n0 + i), v)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(bytes(frames))


class CountdownVoice(QObject):
    def __init__(self, enabled: bool = True) -> None:
        super().__init__()
        self.enabled = enabled
        self._tts = None
        self._lang = "en"
        self._click = None
        try:
            from PySide6.QtTextToSpeech import QTextToSpeech
            tts = QTextToSpeech(self)
            pick, self._lang = pick_voice(tts.availableVoices())
            if pick is not None:
                tts.setVoice(pick)
            tts.setRate(0.35)       # brisk, so each number fits in one second
            tts.setPitch(0.45)      # brighter, more cheerful tone
            tts.setVolume(1.0)
            self._tts = tts
        except Exception:  # noqa: BLE001 - audio is optional
            self._tts = None
        try:
            from PySide6.QtMultimedia import QSoundEffect
            wav = Path(tempfile.gettempdir()) / "robot_arm_shutter.wav"
            _make_click(wav)
            fx = QSoundEffect(self)
            fx.setSource(QUrl.fromLocalFile(str(wav)))
            fx.setVolume(0.9)
            self._click = fx
        except Exception:  # noqa: BLE001
            self._click = None

    def on_tick(self, n: int) -> None:
        """Connect to Sequencer.countdown_tick: n>=1 number, 0 capture, -1 hide."""
        if not self.enabled or n < 0:
            return
        if n == 0:
            if self._click is not None:
                self._click.play()
            if self._tts is not None:
                self._tts.stop()
                self._tts.say(SHOT_WORD)
            return
        if self._tts is not None:
            self._tts.stop()
            self._tts.say(WORDS[self._lang].get(n, str(n)))
