"""WebSocket hub (spec §8.4) + request side-effects collector (WS events, n8n events) run after commit."""
from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from typing import Any

from fastapi import BackgroundTasks, WebSocket

log = logging.getLogger("reloop.ws")


class ConnectionManager:
    def __init__(self) -> None:
        self.rooms: dict[str, set[WebSocket]] = defaultdict(set)
        self.history: list[dict[str, Any]] = []  # last events, handy for debugging (GET /admin/events)

    async def connect(self, room: str, ws: WebSocket) -> None:
        await ws.accept()
        self.rooms[room].add(ws)

    def disconnect(self, room: str, ws: WebSocket) -> None:
        self.rooms[room].discard(ws)

    async def broadcast(self, room: str | None, event: dict[str, Any]) -> None:
        """room=None -> every connected client (e.g. heat_alert)."""
        self.history.append({"room": room, **event})
        self.history = self.history[-100:]
        targets = [ws for r, conns in self.rooms.items() if room is None or r == room for ws in list(conns)]
        text = json.dumps(event, ensure_ascii=False)
        for ws in targets:
            try:
                await ws.send_text(text)
            except Exception:  # noqa: BLE001 - client gone
                for conns in self.rooms.values():
                    conns.discard(ws)


manager = ConnectionManager()


class Effects:
    """Collects side effects during a request; flushed as background tasks after the DB commit."""

    def __init__(self) -> None:
        self.ws_events: list[tuple[str | None, dict[str, Any]]] = []
        self.n8n_events: list[tuple[str, dict[str, Any]]] = []
        self.calls: list[tuple[Any, tuple]] = []  # sync callables run in a thread after commit (never raise)

    def call(self, fn, *args) -> None:
        self.calls.append((fn, args))

    def ws(self, room: str | None, event: dict[str, Any]) -> None:
        self.ws_events.append((room, event))

    def n8n(self, name: str, payload: dict[str, Any]) -> None:
        self.n8n_events.append((name, payload))

    def schedule(self, bg: BackgroundTasks) -> None:
        bg.add_task(self.flush)

    async def flush(self) -> None:
        from .services.n8n_client import post_event

        for room, ev in self.ws_events:
            await manager.broadcast(room, ev)
        if self.n8n_events:
            await asyncio.gather(*(post_event(n, p) for n, p in self.n8n_events), return_exceptions=True)
        for fn, args in self.calls:
            try:
                await asyncio.to_thread(fn, *args)
            except Exception:  # noqa: BLE001 - side effects never break a request
                log.warning("deferred call failed", exc_info=True)
