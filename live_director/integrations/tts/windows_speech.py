from __future__ import annotations

import asyncio
import base64
from typing import Sequence

from live_director.domain.tts import TTSRequest


class WindowsSpeechError(RuntimeError):
    pass


def _escape_ps_single_quoted(value: str) -> str:
    return value.replace("'", "''")


def _encode_powershell(script: str) -> str:
    return base64.b64encode(script.encode("utf-16le")).decode("ascii")


class WindowsSpeechProvider:
    def __init__(self, executable: str = "powershell.exe") -> None:
        self.executable = executable

    async def list_voices(self) -> list[str]:
        script = """
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }
""".strip()
        output = await self._run_script(script)
        return [line.strip() for line in output.splitlines() if line.strip()]

    async def speak(self, request: TTSRequest) -> None:
        request.validate()
        script_lines = [
            "Add-Type -AssemblyName System.Speech",
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer",
            f"$s.Rate = {request.rate}",
            f"$s.Volume = {request.volume}",
        ]
        if request.voice:
            voice = _escape_ps_single_quoted(request.voice)
            script_lines.append(f"$s.SelectVoice('{voice}')")
        text = _escape_ps_single_quoted(request.text)
        script_lines.append(f"$s.Speak('{text}')")
        await self._run_script("\n".join(script_lines), timeout=300.0)

    async def _run_script(self, script: str, timeout: float = 30.0) -> str:
        encoded = _encode_powershell(script)
        process = await asyncio.create_subprocess_exec(
            self.executable,
            "-NoProfile",
            "-EncodedCommand",
            encoded,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
        if process.returncode != 0:
            raise WindowsSpeechError(
                f"PowerShell TTS command failed with exit code {process.returncode}: "
                f"{stderr.decode('utf-8', errors='replace').strip()}"
            )
        return stdout.decode("utf-8", errors="replace")
