"""Rafiq in text mode (fast iteration + demo fallback). Same brain and tools as the voice bot.

  .venv/Scripts/python rafiq/text_cli.py --worker w-am-salah            # needs ANTHROPIC_API_KEY in .env
  .venv/Scripts/python rafiq/text_cli.py --worker w-am-salah --fake     # no API call: scripted fake LLM (tests tools)

Type the worker's words (Darija in Latin or Arabic script). Commands: /quit, /tools (tool call log).
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from envload import load_env, require_keys  # noqa: E402

load_env()  # repo-root .env, before anything reads os.environ
from brain import RafiqBrain, RafiqConfig, ToolExecutor  # noqa: E402
from voice_lines import line_text  # noqa: E402  (fixed lines by id: rafiq/prompts/fixed_lines.yaml)


def _print(t: str) -> None:
    print(t, end="", flush=True)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", default="w-am-salah")
    ap.add_argument("--language", default="darija", choices=["darija", "fr", "en"])
    ap.add_argument("--fake", action="store_true", help="scripted fake LLM, no Anthropic call")
    a = ap.parse_args()
    if not a.fake:
        require_keys(["ANTHROPIC_API_KEY"], "Rafiq text mode",
                     hint="  (or try without a key: rafiq/text_cli.py --fake)")
    cfg = RafiqConfig()
    executor = ToolExecutor(cfg, on_holding=lambda line_id: print(
        f"\n[Rafiq] ({line_id}) {line_text(line_id, a.language)}", flush=True))
    client = None
    if a.fake:
        from tests.fake_llm import scripted_demo_client
        client = scripted_demo_client()
    brain = RafiqBrain(client=client, executor=executor, cfg=cfg, worker_id=a.worker, language=a.language,
                       reason="inbound_text")
    route = f"n8n {cfg.n8n_base_url} (fallback backend {cfg.backend_url})" if cfg.n8n_base_url else \
        f"backend {cfg.backend_url} (N8N_BASE_URL empty)"
    print(f"Rafiq text mode | model={cfg.model if not a.fake else 'FAKE'} | worker={a.worker} | tools via {route}")
    print("Type the worker's words. /quit to stop, /tools for the tool log.\n")
    while not brain.ended:
        try:
            user = input("\n[Worker] ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not user:
            continue
        if user == "/quit":
            break
        if user == "/tools":
            for c in executor.calls:
                print(f"  {c['tool']:26s} via {c['route']:9s} {c['ms']} ms")
            for i in executor.incidents:
                print(f"  incident: {i}")
            continue
        print("[Rafiq] ", end="")
        await brain.turn(user, on_text=_print)
        print()
    print("\n-- call ended --")


if __name__ == "__main__":
    asyncio.run(main())
