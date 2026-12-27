"""Terminal use.

  python -m copilot.cli --test-ai                                   # check the Gemini key, find a free model
  python -m copilot.cli --replay history/GAME.xlsx --day 30 --dry-run   # every tool, no AI
  python -m copilot.cli --replay history/GAME.xlsx --day 30 --report    # the day's status report
  python -m copilot.cli --watch                                     # live: the to-do list as each day arrives
  python -m copilot.cli --replay history/GAME.xlsx --watch --day 2 --seconds-per-day 5   # practise on a saved game
  python -m copilot.cli "What should we produce next?"              # one question to the AI (needs the key)
"""
from __future__ import annotations

import argparse
import json
import time

from . import alerts, conditions, engine, strategy
from .config import load_settings
from .live import LiveFeed, ReplayServer
from .memory import load_history, load_notes
from .model import GameState
from .odata import ExcelSource, ODataSource, cut_to_day
from .report import status_report


def prepare(s0, frames, day=None):
    cond = conditions.detect(frames, s0, day=day)
    s1 = conditions.apply(s0, cond)
    s = strategy.apply(s1, strategy.default_key(s0), GameState(frames, s1, replay_day=day))
    s.detected = cond
    return GameState(frames, s, replay_day=day)


def make_state_provider(settings, replay=None, day=None):
    if replay:
        frames = ExcelSource(replay).load()
        if day:
            frames = cut_to_day(frames, day)
        return lambda: prepare(settings, frames, day)
    feed = LiveFeed(ODataSource(settings.odata_url, settings.odata_user, settings.odata_password))

    def get_state():
        feed.check(min_interval=5)
        return prepare(settings, feed.frames)
    return get_state


def watch(s, a):
    if a.replay:
        source = ReplayServer(ExcelSource(a.replay).load(), start_day=a.day or 1, seconds_per_day=a.seconds_per_day)
        every = min(a.every, max(0.05, a.seconds_per_day / 3))
    else:
        source = ODataSource(s.odata_url, s.odata_user, s.odata_password)
        every = a.every
    feed = LiveFeed(source)
    brief = None
    if a.brief and s.has_chat_key():
        from .agent import daily_brief as brief
    print("Watching the game. Ctrl + C to stop.")
    try:
        while True:
            try:
                new = feed.check()
            except Exception as e:  # noqa: BLE001
                print(f"{time.strftime('%H:%M:%S')}  can't reach the game server: {e}. Retrying.")
                new = False
            if new and feed.frames:
                st = prepare(s, feed.frames, feed.day if feed.replay else None)
                al = alerts.daily_alerts(st)
                print(f"\n{time.strftime('%H:%M:%S')}  Day {st.day} (round {st.round}, day {st.day_in_round})")
                line = alerts.brief_line(al, st.day)
                if brief:
                    ai, why = brief(s, alerts.brief_facts(st, engine.snapshot(st), al))
                    line = ai or f"{line}  ({why})"
                print("  " + line)
                for x in al:
                    print(f"  [{x['level']:>5}] {x['text']}")
                if st.day >= st.r.total_days or (a.until and st.day >= a.until):
                    break
            time.sleep(every)
    except KeyboardInterrupt:
        pass


def main():
    ap = argparse.ArgumentParser(description="ERPsim Co-pilot (Manufacturing)")
    ap.add_argument("question", nargs="*", help="ask one question and exit")
    ap.add_argument("--config", default=None)
    ap.add_argument("--replay", help="saved game workbook (one sheet per OData table)")
    ap.add_argument("--day", type=int, help="replay day (1-80)")
    ap.add_argument("--dry-run", action="store_true", help="print every engine tool, no AI call")
    ap.add_argument("--report", action="store_true", help="print the status report")
    ap.add_argument("--watch", action="store_true", help="print the to-do list as each new day arrives")
    ap.add_argument("--brief", action="store_true", help="with --watch: AI brief each day")
    ap.add_argument("--seconds-per-day", type=float, default=5.0)
    ap.add_argument("--every", type=float, default=5.0)
    ap.add_argument("--until", type=int)
    ap.add_argument("--test-ai", action="store_true", help="check the AI key and find a model that answers")
    a = ap.parse_args()
    s = load_settings(a.config)
    if a.test_ai:
        from .agent import test_ai
        print(json.dumps(test_ai(s), indent=1))
        return
    if a.watch:
        watch(s, a)
        return
    get_state = make_state_provider(s, a.replay, a.day)
    if a.report:
        print(status_report(get_state()))
        return
    if a.dry_run:
        import copilot.agent  # noqa: F401 - registers every tool
        st = get_state()
        for name, (fn, _) in engine.TOOLS.items():
            print(f"\n===== {name} =====")
            print(json.dumps(fn(st), indent=1, ensure_ascii=False, default=str)[:4000])
        return
    if not s.has_chat_key():
        raise SystemExit(f"Add {s.chat_key_name()} to .env (edit_settings.cmd), or use --dry-run.")
    from .agent import Copilot

    bot = Copilot(s, get_state, load_notes(s.memory_dir), load_history(s.history_dir, s))
    if a.question:
        print(bot.ask(" ".join(a.question))["answer"])
        return
    print("ERPsim Co-pilot. Ask a question (empty line to quit).")
    while True:
        q = input("\n> ").strip()
        if not q:
            break
        print(bot.ask(q)["answer"])


if __name__ == "__main__":
    main()
