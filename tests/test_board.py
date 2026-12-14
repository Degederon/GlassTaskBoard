"""Checks for the task store's overdue warnings. Run with: python3 tests/test_board.py

board.py needs Home Assistant, so this file stands in small fakes for the parts it uses.
"""

import importlib
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ = timezone(timedelta(hours=-5))
CLOCK = {"now": datetime(2026, 11, 2, 7, 0, tzinfo=TZ)}
FIRED = []


def _module(name, **attrs):
    mod = types.ModuleType(name)
    mod.__dict__.update(attrs)
    sys.modules[name] = mod
    return mod


class _Store:
    def __init__(self, *args):
        pass

    def async_delay_save(self, *args):
        pass


dt = types.SimpleNamespace(
    now=lambda: CLOCK["now"],
    utcnow=lambda: CLOCK["now"].astimezone(timezone.utc),
    as_utc=lambda d: d.astimezone(timezone.utc),
    as_local=lambda d: d.astimezone(TZ),
)
_module("homeassistant")
_module("homeassistant.core", HomeAssistant=object, callback=lambda f: f)
_module("homeassistant.helpers")
_module("homeassistant.helpers.dispatcher", async_dispatcher_send=lambda *a: None)
_module("homeassistant.helpers.storage", Store=_Store)
_module("homeassistant.util", dt=dt)

# Load the integration's modules without running its __init__.py (which sets up Home Assistant).
package = types.ModuleType("glass_tasks")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "glass_tasks")]
sys.modules["glass_tasks"] = package
board_mod = importlib.import_module("glass_tasks.board")
EVENT_OVERDUE = importlib.import_module("glass_tasks.const").EVENT_OVERDUE

hass = types.SimpleNamespace(bus=types.SimpleNamespace(async_fire=lambda event, data: FIRED.append((event, data))))


def at(hour, minute=0):
    return datetime(2026, 11, 2, hour, minute, tzinfo=TZ)


def warnings():
    return sum(1 for event, _ in FIRED if event == EVENT_OVERDUE)


CASES = []


def case(name, got, want):
    CASES.append((name, got, want))


board = board_mod.TaskBoard(hass)
CLOCK["now"] = at(6)
task_id = board.save_task(None, title="Feed the dog", repeat="daily", times=["08:00"])["id"]


def tick(hour, minute=0):
    CLOCK["now"] = at(hour, minute)
    board.refresh(CLOCK["now"])
    return board.get(task_id)["status"]


case("due before 8", tick(7, 59), "due")
case("overdue at 8:01", tick(8, 1), "overdue")
case("one warning when it goes overdue", warnings(), 1)
tick(8, 2)
case("no second warning a minute later", warnings(), 1)

CLOCK["now"] = at(8, 5)
board.complete(task_id, by="member.sam", by_name="Sam")
case("done after it's ticked off", tick(8, 6), "done")

board.undo(task_id)
case("overdue again after undo", tick(8, 7), "overdue")
case("undo brings the warning back", warnings(), 2)
tick(8, 8)
case("...only once", warnings(), 2)

failed = [c for c in CASES if c[1] != c[2]]
for name, got, want in CASES:
    print(("ok   " if got == want else "FAIL ") + name + ("" if got == want else f"  (got {got!r}, want {want!r})"))
print(f"\n{len(CASES) - len(failed)} of {len(CASES)} passed")
sys.exit(1 if failed else 0)
