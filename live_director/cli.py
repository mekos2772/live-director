from __future__ import annotations

import argparse
import asyncio
import json

from live_director.config import AppConfig, ensure_app_dirs
from live_director.control import LiveDirectorController
from live_director.integrations.tts.windows_speech import WindowsSpeechError
from live_director.integrations.vtube.client import VTubeStudioError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Live Director CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("state", help="Query VTube Studio API state")
    subparsers.add_parser("list-hotkeys", help="Query current model, hotkeys, and loaded action profile")
    subparsers.add_parser("list-voices", help="List local Windows TTS voices")
    trigger_parser = subparsers.add_parser("trigger", help="Trigger a semantic action")
    trigger_parser.add_argument("action_name", help="Semantic action name, for example: surprised")
    trigger_parser.add_argument("--reason", default="manual test", help="Optional reason label")
    speak_parser = subparsers.add_parser("speak", help="Speak a line with local Windows TTS")
    speak_parser.add_argument("text", help="Text to speak")
    speak_parser.add_argument("--voice", default=None, help="Optional installed Windows voice name")
    speak_parser.add_argument("--rate", type=int, default=0, help="Speech rate from -10 to 10")
    speak_parser.add_argument("--volume", type=int, default=100, help="Speech volume from 0 to 100")
    return parser


async def async_main() -> None:
    ensure_app_dirs()
    config = AppConfig()
    controller = LiveDirectorController(config=config)
    args = build_parser().parse_args()
    try:
        if args.command == "state":
            print(json.dumps({"api_state": await controller.vtube_state()}, ensure_ascii=False, indent=2))
            return
        if args.command == "list-hotkeys":
            print(json.dumps(await controller.vtube_hotkeys(), ensure_ascii=False, indent=2))
            return
        if args.command == "trigger":
            print(
                json.dumps(
                    await controller.trigger_action(args.action_name, args.reason),
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return
        if args.command == "list-voices":
            print(json.dumps(await controller.list_voices(), ensure_ascii=False, indent=2))
            return
        if args.command == "speak":
            print(
                json.dumps(
                    await controller.speak(args.text, args.voice, args.rate, args.volume),
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return
    except VTubeStudioError as exc:
        print(
            "VTube Studio request failed.\n"
            f"Reason: {exc}\n"
            "Check that VTube Studio is open, API access is enabled, and the model profile exists."
        )
    except WindowsSpeechError as exc:
        print(
            "Local TTS request failed.\n"
            f"Reason: {exc}"
        )


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
