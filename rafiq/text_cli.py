"""Rafiq in text mode (fast iteration + demo fallback). Same brain and tools as the voice bot.

  .venv/Scripts/python rafiq/text_cli.py --worker w-am-salah            # needs ANTHROPIC_API_KEY in .env
  .venv/Scripts/python rafiq/text_cli.py --worker w-am-salah --fake     # no API call: scripted fake LLM (tests tools)

Type the worker's words (Darija in Latin or Arabic script). Commands: /quit, /tools (tool call log).
Each session is saved in UTF-8 to rafiq/logs/<date-time>.md (turns, tools with route n8n/direct, timings, script
checks): open it in VS Code / a browser, because PowerShell shows Arabic reversed. The path is printed at the end.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from envload import load_env, require_keys  # noqa: E402

load_env()  # repo-root .env, before anything reads os.environ
from brain import RafiqBrain, RafiqConfig, ToolExecutor, preflight  # noqa: E402
from voice_lines import line_text  # noqa: E402  (fixed lines by id: rafiq/prompts/fixed_lines.yaml)


LOG_DIR = Path(__file__).resolve().parent / "logs"


def _print(t: str) -> None:
    print(t, end="", flush=True)


class ConversationLog:
    """Markdown log of one text session, written in UTF-8 as it goes (nothing lost on Ctrl+C or a crash)."""

    def __init__(self, log_dir: Path = LOG_DIR, now: datetime | None = None):
        now = now or datetime.now()
        log_dir.mkdir(parents=True, exist_ok=True)
        self.path = log_dir / f"{now:%Y-%m-%d_%H-%M-%S}.md"
        n = 1
        while self.path.exists():
            n += 1
            self.path = log_dir / f"{now:%Y-%m-%d_%H-%M-%S}_{n}.md"
        self.turns = 0
        self._write(f"# Rafiq text session {now:%Y-%m-%d %H:%M:%S}\n\n")

    def _write(self, text: str) -> None:
        with open(self.path, "a", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def header(self, **fields) -> None:
        self._write("".join(f"- **{k}**: {v}\n" for k, v in fields.items()) + "\n")

    def note(self, text: str) -> None:
        self._write(f"> {text}\n\n")

    def turn(self, worker: str, rafiq: str, seconds: float, tools: list[dict], events: list[dict],
             holding: list[str]) -> None:
        self.turns += 1
        out = [f"## Turn {self.turns} ({datetime.now():%H:%M:%S}, {seconds:.1f} s)\n",
               f"**Worker:** {worker}\n", f"**Rafiq:** {rafiq}\n"]
        for h in holding:
            out.append(f"*(holding line said: {h})*\n")
        if tools:
            out.append("| tool | route | ms |\n|---|---|---|")
            out += [f"| {c['tool']} | {c['route']} | {c['ms']} |" for c in tools]
            out.append("")
        for e in events:
            out.append(f"*script check: {e['status']}; Latin words {e.get('latin_words')}; "
                       f"model wrote: {e.get('original', '')!r}*\n")
        self._write("\n".join(out) + "\n\n")

    def footer(self, executor: ToolExecutor, seconds: float) -> None:
        routes: dict[str, int] = {}
        for c in executor.calls:
            routes[c["route"]] = routes.get(c["route"], 0) + 1
        self._write(f"---\n- turns: {self.turns}, duration {seconds:.0f} s\n- tool routes: {routes}\n"
                    f"- incidents: {executor.incidents or 'none'}\n")


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", default="w-am-salah")
    ap.add_argument("--language", default="darija", choices=["darija", "fr", "en"])
    ap.add_argument("--fake", action="store_true", help="scripted fake LLM, no Anthropic call")
    ap.add_argument("--log-dir", default=str(LOG_DIR), help="where the session .md log is written")
    a = ap.parse_args(argv)
    if not a.fake:
        require_keys(["ANTHROPIC_API_KEY"], "Rafiq text mode",
                     hint="  (or try without a key: rafiq/text_cli.py --fake)")
    cfg = RafiqConfig()
    holding: list[str] = []

    def on_holding(line_id: str) -> None:
        said = line_text(line_id, a.language)
        holding.append(said)
        print(f"\n[Rafiq] ({line_id}) {said}", flush=True)

    executor = ToolExecutor(cfg, on_holding=on_holding)
    client = None
    if a.fake:
        from tests.fake_llm import scripted_demo_client
        client = scripted_demo_client()
    brain = RafiqBrain(client=client, executor=executor, cfg=cfg, worker_id=a.worker, language=a.language,
                       reason="inbound_text")
    log = ConversationLog(Path(a.log_dir))
    started = time.perf_counter()
    try:
        pre = await preflight(executor, a.worker)  # n8n health once + is there a mission to offer?
        model = cfg.model if not a.fake else "FAKE"
        print(f"Rafiq text mode | model={model} | worker={a.worker} | tools via {pre['route']}")
        log.header(worker=a.worker, language=a.language, model=model, tools=pre["route"],
                   missions_available=pre["missions"], heat_level=pre.get("heat_level"))
        for h in pre["hints"]:
            print(f"HINT: {h}")
            log.note(f"HINT: {h}")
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
            n_calls, n_events = len(executor.calls), len(brain.events)
            holding.clear()
            t0 = time.perf_counter()
            print("[Rafiq] ", end="")
            said = await brain.turn(user, on_text=_print)
            print()
            log.turn(user, said, time.perf_counter() - t0, executor.calls[n_calls:], brain.events[n_events:],
                     list(holding))
        print("\n-- call ended --")
    finally:
        log.footer(executor, time.perf_counter() - started)
        print(f"Conversation log (UTF-8, open it in VS Code to read the Arabic): {log.path}")
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Arabic on the Windows console
        try:
            _s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    sys.exit(asyncio.run(main()))
