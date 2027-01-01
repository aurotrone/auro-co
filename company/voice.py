"""The spoken standup: the morning report, read out loud.

gTTS is the first choice (small, one pip install); espeak-ng is the offline fallback.
No engine on the machine: say() returns None and the runner says so in one line.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path


def speak(text: str, out: Path) -> str | None:
    """Reads `text` aloud into `out`; returns the file path, or None when no voice engine is there."""
    clean = _for_speech(text)
    if not clean.strip():
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        from gtts import gTTS
        gTTS(text=clean[:4000], lang="hi").save(str(out))
        return str(out)
    except Exception:
        pass
    try:  # offline fallback
        if subprocess.run(["which", "espeak-ng"], capture_output=True).returncode == 0:
            subprocess.run(["espeak-ng", "-v", "hi", "-w", str(out), clean[:3000]], check=True)
            return str(out)
    except Exception:
        pass
    return None


def _for_speech(text: str) -> str:
    """Markdown out, links out: what is left reads like speech."""
    lines = []
    for line in text.splitlines():
        line = re.sub(r"#+\s*", "", line)
        line = re.sub(r"\*+", "", line)
        line = re.sub(r"https?://\S+", "link", line)
        line = re.sub(r"`[^`]*`", "code", line)
        lines.append(line.strip())
    return ". ".join(line for line in lines if line)
