"""Rafiq in text mode (fast iteration + demo fallback). Same brain and tools as the voice bot.

  .venv/Scripts/python rafiq/text_cli.py --worker w-am-salah            # needs ANTHROPIC_API_KEY in .env
  .venv/Scripts/python rafiq/text_cli.py --worker w-am-salah --fake     # no API call: scripted fake LLM (tests tools)
  .venv/Scripts/python rafiq/text_cli.py --call-reason delivery_confirmed --mission <id>   # confirmation call
  .venv/Scripts/python rafiq/text_cli.py --call-reason payment_check --mission <id>        # "did you get the cash?"

Type the worker's words (Darija in Latin or Arabic script). Commands: /quit, /tools (tool call log).
Each session is saved in UTF-8 to rafiq/logs/<date-time>.md (turns, tools with route n8n/direct, timings, script
checks): open it in VS Code / a browser, because PowerShell shows Arabic reversed. The path is printed at the end.
"""
from __future__ import annotations

import argparse
import asyncio
import json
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
             holding: list[str], route: dict | None = None) -> None:
        self.turns += 1
        out = [f"## Turn {self.turns} ({datetime.now():%H:%M:%S}, {seconds:.1f} s)\n",
               f"**Worker:** {worker}\n", f"**Rafiq:** {rafiq}\n"]
        if route:
            out.append(f"*route: **{route['route']}** ({route.get('topic')}, safety guess {route.get('safety')}; "
                       f"{route.get('reason')}; by {route.get('by')}, {route.get('ms')} ms)*\n")
        for h in holding:
            out.append(f"*(fixed line said: {h})*\n")
        if tools:
            out.append("| tool | route | ms |\n|---|---|---|")
            out += [f"| {c['tool']} | {c['route']} | {c['ms']} |" for c in tools]
            out.append("")
        for e in events:
            if e.get("type") == "deliberate":
                ans = e.get("answer") or {}
                out.append(f"*deliberate: {e.get('ms')} ms; severity {e.get('severity')}; first check "
                           f"{e.get('first_problems')}; rewritten {bool(e.get('rewritten'))}; final problems "
                           f"{e.get('problems')}; fallback {e.get('fallback')}; error {e.get('error')}*\n")
                if ans:
                    out.append("<details><summary>structured answer (only reply_darija is spoken)</summary>\n\n"
                               f"```json\n{json.dumps(ans, ensure_ascii=False, indent=1)}\n```\n</details>\n")
            else:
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
    ap.add_argument("--call-reason", default="inbound_text",
                    help="inbound_text | morning_offer | delivery_confirmed (outbound confirmation call) | "
                         "payment_check (collaborator paid cash: Rafiq asks the worker; type yes/no or 1/2)")
    ap.add_argument("--mission", default=None, help="mission id (with --call-reason delivery_confirmed / payment_check)")
    ap.add_argument("--fast-only", action="store_true", help="disable the deliberate path (every turn fast)")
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
                       reason=a.call_reason, mission_id=a.mission, deliberate=not a.fast_only)

    def on_line(line_id: str, text: str) -> None:  # fixed lines: thinking, protection, delivery, after decline
        holding.append(f"[{line_id}] {text}")
        print()
        print(f"[Rafiq] ({line_id}) {text}", flush=True)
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
        opening = await brain.opening(on_text=lambda t: print(f"[Rafiq] {t}", flush=True), on_line=on_line)
        if opening:
            log.note(f"OPENING ({a.call_reason}): " + " ".join(opening))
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
            said = await brain.turn(user, on_text=_print, on_line=on_line)
            print()
            log.turn(user, said, time.perf_counter() - t0, executor.calls[n_calls:], brain.events[n_events:],
                     list(holding), brain.routes[-1] if brain.routes else None)
        print("\n-- call ended --")
    finally:
        try:
            await brain.close()  # memory for the next call if end_call was not called
        except Exception:  # noqa: BLE001
            pass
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
