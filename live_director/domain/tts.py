from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class TTSRequest:
    text: str
    voice: str | None = None
    rate: int = 0
    volume: int = 100

    def validate(self) -> None:
        if not self.text.strip():
            raise ValueError("TTS text must not be empty")
        if not -10 <= self.rate <= 10:
            raise ValueError("TTS rate must be between -10 and 10")
        if not 0 <= self.volume <= 100:
            raise ValueError("TTS volume must be between 0 and 100")
