"""Operator "all events open" mode (state flag) for natural event modules.

When ``state["all_events_open"]`` is true the natural event modules treat
their event as active for the account while still using the real client
config, real handlers, persistent state, audit and ledger.  The window is
anchored to ``state["events_force_base_ts"]`` (written once when the flag is
enabled) so start_ts/cycle_start stay stable across requests and saved state
keeps matching on later logins.  Accounts without the flag keep the normal
estimated calendar and eligibility gates unchanged.
"""
from __future__ import annotations

import time

KEY = "all_events_open"
BASE_KEY = "events_force_base_ts"
SPAN = 365 * 86400
LEAD = 3600


def enabled(data) -> bool:
    return isinstance(data, dict) and bool(data.get(KEY))


def base(data: dict, now: int | None = None) -> int:
    try:
        b = int(data.get(BASE_KEY) or 0)
    except (TypeError, ValueError):
        b = 0
    if b > 0:
        return b
    if now is None:
        now = int(time.time())
    created = data.get("created") or data.get("new_player_seeded_ts") or now
    try:
        created = int(created)
    except (TypeError, ValueError):
        created = int(now)
    return created - (created % 86400)


def times(data: dict, now: int | None = None, *, lead: int = LEAD,
          span: int = SPAN) -> tuple[int, int, int]:
    b = base(data, now)
    start = b - lead
    return start, start + span, b


def window(data: dict, now: int | None = None, *, span: int = SPAN,
           **fields) -> dict:
    start, end, b = times(data, now, span=span)
    out = {
        "active": True, "start_ts": start, "end_ts": end,
        "cycle_index": 0, "cycle_start": b, "serial_no": 1,
        "start_day": 1, "anchor": b,
    }
    out.update(fields)
    return out


def cycle(data: dict, now: int | None = None, *, span: int = SPAN,
          **fields) -> dict:
    start, end, b = times(data, now, span=span)
    out = {
        "cycle_index": 0, "cycle_start": b, "start_ts": start, "end_ts": end,
        "serial_no": 1, "start_day": 1, "open": True, "grace": False,
        "anchor": b,
    }
    out.update(fields)
    return out
