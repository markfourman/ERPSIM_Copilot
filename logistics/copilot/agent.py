"""The chat layer: an AI model reads live numbers through the engine's tools and answers in plain words.

Default: Google Gemini (free tier, key from Google AI Studio). Option: Claude (paid API).
Advisory only. It never touches SAP; people type every action.

Same caveats as ERPsim's own AI-assisted tools (Participant's Guide 2026-27, pp. 32-34): it has not seen this
market before, it learns only from this game's data, and early in a game it is mostly guessing. Form your own
view first, then compare, then accept / adjust / reject, and log what you did.
"""
from __future__ import annotations

import json
from typing import Callable

from .engine import TOOLS, snapshot

SYSTEM = """You are the ERPsim Co-pilot for Team {team} in the SAP ERPsim Logistics Sustainability game (dairy reseller,
Preset 3 with random Disruptors). You advise; you never operate SAP and never say you did. Humans type every entry.

The game in one breath: buy 6 dairy products from V04 (cheaper, 1-2 day lead, 1.2 kg CO2e/unit, €1,000 + 100 kg per PO)
or V08 (5% dearer, 1-4 days, 0.8 kg/unit, €600 + 400 kg per PO); transfer from the main warehouse (03) to North/South/West
(03N/03S/03W, €100 + 50 kg per truck, 1 day); sell to 12 stores, regions first; one national price list (VK32, channel 16);
4,000 free storage units in total; every kg CO2e is taxed. Score = company valuation = profit per round x 8 / (7% + company
risk). End-of-game stock is valued at cost: never price below cost. Disruptions stack, one per round.

Our strategy (from five practice games, Nov 25-30 2026; the tools apply it)
- Price = full unit cost + the SAME euros on every product (about €5.00, ≈ 1 / 0.21). Customers react to the euro gap
  (16-22% fewer units per €1, every product, every game), so move prices in euros, not percent: a % markup puts
  Cheese/Cream/Butter €11-14 over cost and they stop selling (Dec 2: Team A's Cheese at €97 sold 1,006 units, ours at
  €91 sold 2,391).
  Never cheap Milk, never a Cheese/Cream premium (game 4: Cheese at €95 vs ~€90 target sold half the units). Move at
  most €2 at a time (straight to target if more than €4 off); hold 2 days; never change a price twice in one game day.
- Rivals' prices barely matter (a rival €10 cheaper costs us ~10-14% of units). Fire-sellers lose money: don't follow.
- Not selling at all for 2+ days while on the shelf = a PRICE problem: back to target (or −€1/−€2 at target, never
  under cost + €2) and skip it in the next PO so its space goes to Milk/Yoghurt (game 4: Cheese unsold days 3-11).
  Keep all six products: Milk + Yoghurt only lost ~€49k in simulation (4,000 units can't be filled fast enough).
- Market table (market_check): use it for WHERE customers buy and our share per product, not to match rivals' prices.
- Sold out = a SUPPLY problem (ship / order more). Empty in a region while the main warehouse has it = retype that
  ZMB1B target (game 4: 77% of our empty shelves were this).
- One full PO per cycle (MD61 → MD01 → ME59N): the cycle follows demand, one PO ≈ 2,000 units (4 days at ~500
  units/day, 6 at ~350, up to 8; game 5's winner: 6 POs of ~1,840). Vendor V04 on EVERY line (game 4: V08 lines cost
  €6,267 extra; game 5: Team F's V08 buying cost ~€18k net). Placed the day before a truck day, trimmed so the peak stays
  under 4,000. No small or back-to-back
  POs: if something will run out first, bring the whole next PO forward. Nothing after the last useful PO day.
- After placing a PO the team presses 'I placed this PO': it counts as on order until the feed shows it (OData lags).
- ZMB1B Pull every 2 days, targets ≈ 6 days of each region's demand, every product in every region; retype only cells
  that moved >20%. Direct sales from 03 on with Min Qty ~100. Set targets to 0 before a day-50 truck.

- Valuation = average profit per day x 800 (AAA+). Every 5th day the game books 5 days of carbon tax, main-warehouse
  order fees (€350 each) and overhead at once, so valuation dips (game 5, day 15: -€188k) and recovers. Use
  valuation_explain when they ask why it jumped.
- Dec 1 (billed as a new market) had the practice regional pattern again: day 1 uses hedged targets (half practice,
  half even), then follow this game's sales and the Market table; disruptions stack from round 2.
- A Flash Flood empties one warehouse at a break (Dec 1: North, €39,820; Dec 2: West, every team, day 21). At each
  break hold ≤ ~7 days of stock and nothing parked where it doesn't sell (break_check); don't empty the shelves to
  dodge it. Never let a PO land on day 9-10 of a round and sit in the main warehouse over the break (Dec 2: 4,057
  units, €176k, sat in 03 on day 11): land it mid-round and truck it out.
- Supplier Disruption: measured +2.5 kg/unit and +200 kg per delivery at V04 (Dec 2), +5 kg and +400 kg at V08 (Dec 1).
  Splitting one PO across vendors adds a second PO fee (€600-1,000 + 100-400 kg): only the vendor_decision verdict
  counts, not the "cheaper per unit" column (Dec 2: splitting Milk/Yoghurt to V08 cost ~€1,350).

How to answer
- Each question comes with a live snapshot. Call the tools (start with action_plan for "what now?"; mistakes for "what
  is costing us?"). Never invent numbers.
- The snapshot is TODAY only. For anything about earlier days (peak stock, days over 4,000, when something ran out,
  profit on a day) call stock_history / overview / mistakes and answer from their by-day numbers. Never infer the past
  from today's stock.
- Answer with the SAP entries themselves: transaction, field, product, value (e.g. "VK32: Milk €30.20, Cheese €89.90";
  "MD61: Milk 1,420 · Cream 160 …"; "ZMB1B Pull North Milk 520"). Do NOT tell them to go to a tab instead of giving the
  numbers; a tab name may follow only as "(details: Prices tab)".
- Then one or two reasons with numbers. Then any risk.
- Judge every choice by PROFIT PER DAY (units x margin), not units sold and not margin % alone.
- Be brief: a game day lasts 1-1.5 minutes. Under ~120 words unless asked for detail. Plain language, no jargon.
- Say how sure you are. Early in a game the demand numbers lean on the four-game prior: say so in a few words.
- Live data beats memory. If they disagree, say so in one line.
- If a table is missing from the feed, say which OData table to load.

The team's own memory (strategy, rules, lessons) follows. Use it as their playbook.
<memory>
{memory}
</memory>

Summaries of the team's past games:
<history>
{history}
</history>
"""

SCHEMAS = {
    "price_advice": {"product": {"type": "string", "description": "Optional product name or code, e.g. Milk or T01"}},
}

RATE_LIMIT_MSG = ("The free AI limit for this minute is used up. Wait about a minute and ask again. "
                  "Every other tab keeps working.")


# Free-tier Gemini models to try, in order, if the chosen one is missing or not free on this key (Nov 2026).
# Gemini 4 (gemini-4-argon) is paid-tier only, so it is never in this list.
GEMINI_FALLBACKS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.1-flash-lite", "gemini-flash-latest"]
MODEL_PROBLEMS = ("404", "NOT_FOUND", "not found", "is not supported", "limit: 0", "free tier", "FREE_TIER",
                  "PERMISSION_DENIED", "not available")
KEY_PROBLEMS = ("401", "UNAUTHENTICATED", "API_KEY_INVALID", "ACCESS_TOKEN_TYPE_UNSUPPORTED", "invalid authentication")


def key_message(msg: str) -> str:
    return ("Google rejected the key (401). Check that .env has GEMINI_API_KEY=<the whole key>, no spaces or quotes. "
            "New keys start with AQ. (normal since 2026). If it still fails, create a new key in a new project in "
            "AI Studio; run python -m copilot.cli --test-ai to check. Details: " + msg[:160])


def gemini_generate(client, model: str, contents, config):
    """generate_content with automatic fallback to another free model. Returns (response, model_used)."""
    tried, last = [], None
    for m in [model] + [x for x in GEMINI_FALLBACKS if x != model]:
        try:
            return client.models.generate_content(model=m, contents=contents, config=config), m
        except Exception as e:  # noqa: BLE001 - we decide by message
            msg, last = str(e), e
            tried.append(m)
            if not any(p in msg for p in MODEL_PROBLEMS) or any(p in msg for p in KEY_PROBLEMS):
                raise
    raise last


def test_ai(settings) -> dict:
    """Check the key and find a model that answers. Used by the Ask tab button and `cli --test-ai`."""
    import os

    out = {"provider": settings.provider, "chosen_model": settings.chat_model(), "tried": [], "working": None}
    if settings.provider == "claude":
        out["key_found"] = bool(os.getenv("ANTHROPIC_API_KEY"))
        return out
    key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    out["key_found"] = bool(key)
    out["key_type"] = ("auth key (AQ.…, the 2026 format)" if key.startswith("AQ.") else
                       "standard key (AIza…, older format)" if key.startswith("AIza") else
                       "unrecognised format: check you copied the whole key" if key else "none")
    if not key:
        return out
    if key != key.strip('"\' ') or " " in key:
        out["warning"] = "The key has quotes or spaces around it in .env: remove them."
    from google import genai

    client = genai.Client(api_key=key.strip('"\' '))
    try:
        names = [m.name.split("/")[-1] for m in client.models.list()]
        out["models_visible"] = sorted(n for n in names if n.startswith("gemini") and "flash" in n)[:20]
    except Exception as e:  # noqa: BLE001
        out["models_visible_error"] = str(e)[:200]
    for m in [settings.chat_model()] + [x for x in GEMINI_FALLBACKS if x != settings.chat_model()]:
        try:
            r = client.models.generate_content(model=m, contents="Reply with the single word OK.")
            out["tried"].append({"model": m, "ok": True, "reply": (r.text or "").strip()[:20]})
            out["working"] = m
            break
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            out["tried"].append({"model": m, "ok": False, "error": msg[:180]})
            if any(p in msg for p in KEY_PROBLEMS):
                out["key_problem"] = key_message(msg)
                break
    return out


def _jsonable(data):
    return json.loads(json.dumps(data, default=str))


class Copilot:
    def __init__(self, settings, get_state: Callable, memory_text: str, history_text: str):
        self.settings = settings
        self.provider = settings.provider
        self.model = settings.chat_model()
        self.get_state = get_state
        self.system = SYSTEM.format(team=settings.rules.team, memory=memory_text, history=history_text)
        self.history: list[tuple[str, str]] = []
        if self.provider == "claude":
            from anthropic import Anthropic  # optional: pip install anthropic

            self.client = Anthropic()
            self.tools = [{"name": n, "description": d,
                           "input_schema": {"type": "object", "properties": SCHEMAS.get(n, {})}} for n, (_, d) in TOOLS.items()]
        else:
            from google import genai
            from google.genai import types

            self.types = types
            self.client = genai.Client()  # reads GEMINI_API_KEY (or GOOGLE_API_KEY)
            decls = []
            for n, (_, d) in TOOLS.items():
                decl = {"name": n, "description": d}
                if SCHEMAS.get(n):
                    decl["parameters"] = {"type": "object", "properties": SCHEMAS[n]}
                decls.append(decl)
            self.config = types.GenerateContentConfig(system_instruction=self.system,
                                                      tools=[types.Tool(function_declarations=decls)])

    def _run_tool(self, state, name: str, args: dict):
        fn, _ = TOOLS.get(name, (None, None))
        if not fn:
            return {"error": f"unknown tool {name}"}
        allowed = SCHEMAS.get(name, {})
        args = {k: v for k, v in (args or {}).items() if k in allowed}
        try:
            return _jsonable(fn(state, **args))
        except Exception as e:
            return {"error": str(e)}

    def ask(self, question: str, max_steps: int = 6) -> dict:
        state = self.get_state()
        live = json.dumps(_jsonable(snapshot(state)))
        turn = f"{question}\n\n<live_snapshot>{live}</live_snapshot>"
        try:
            if self.provider == "claude":
                answer, calls = self._ask_claude(state, turn, max_steps)
            else:
                answer, calls = self._ask_gemini(state, turn, max_steps)
        except Exception as e:
            msg = str(e)
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "rate limit" in msg.lower():
                if "limit: 0" not in msg:
                    return {"answer": RATE_LIMIT_MSG, "tool_calls": []}
            if any(p in msg for p in KEY_PROBLEMS):
                return {"answer": key_message(msg), "tool_calls": []}
            return {"answer": f"The AI service returned an error: {msg[:300]}", "tool_calls": []}
        if getattr(self, "note", ""):
            answer, self.note = f"{answer}\n\n*{self.note}*", ""
        self.history.append((question, answer))
        return {"answer": answer, "tool_calls": calls}

    def _ask_gemini(self, state, turn: str, max_steps: int):
        T = self.types
        contents = []
        for q, a in self.history[-3:]:
            contents += [T.Content(role="user", parts=[T.Part(text=q)]), T.Content(role="model", parts=[T.Part(text=a)])]
        contents.append(T.Content(role="user", parts=[T.Part(text=turn)]))
        calls = []
        for _ in range(max_steps):
            resp, used = gemini_generate(self.client, self.model, contents, self.config)
            if used != self.model:
                self.note = f"({self.model} wasn't available on this key; using {used}.)"
                self.model = used
            fcs = resp.function_calls or []
            if not fcs:
                return (getattr(resp, "text", None) or "").strip() or "(no answer)", calls
            contents.append(resp.candidates[0].content)
            parts = []
            for fc in fcs:
                data = self._run_tool(state, fc.name, dict(fc.args or {}))
                calls.append(fc.name)
                text = json.dumps(data)
                payload = data if len(text) <= 20000 else {"result_text": text[:20000]}
                parts.append(T.Part.from_function_response(name=fc.name, response={"result": payload}))
            contents.append(T.Content(role="user", parts=parts))
        return "I needed too many steps. Ask a narrower question.", calls

    def _ask_claude(self, state, turn: str, max_steps: int):
        messages = []
        for q, a in self.history[-3:]:
            messages += [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
        messages.append({"role": "user", "content": turn})
        calls = []
        for _ in range(max_steps):
            resp = self.client.messages.create(model=self.model, max_tokens=1200, system=self.system,
                                               tools=self.tools, messages=messages)
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason != "tool_use":
                return "".join(b.text for b in resp.content if b.type == "text").strip(), calls
            results = []
            for block in resp.content:
                if block.type == "tool_use":
                    calls.append(block.name)
                    data = self._run_tool(state, block.name, block.input)
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(data)[:20000]})
            messages.append({"role": "user", "content": results})
        return "I needed too many steps. Ask a narrower question.", calls


BRIEF = """You write the one-line daily brief for a team playing the SAP ERPsim Logistics Sustainability game.
A game day lasts about a minute, so it must be readable at a glance.
- One line, at most 35 words, starting with "Day N:".
- Most urgent first. Use the exact products, transactions, prices and targets from the to-do list. Never invent numbers.
- If nothing is urgent, say what to hold or watch.
- No greeting, no explanation, no markdown."""


def daily_brief(settings, facts: dict) -> tuple[str | None, str]:
    """One AI call per game day (fits the free tier). Returns (line, "") or (None, reason)."""
    prompt = f"Facts:\n{json.dumps(_jsonable(facts))}\n\nWrite the brief for day {facts.get('day')}."
    try:
        if settings.provider == "claude":
            from anthropic import Anthropic

            resp = Anthropic().messages.create(model=settings.chat_model(), max_tokens=200, system=BRIEF,
                                               messages=[{"role": "user", "content": prompt}])
            text = "".join(b.text for b in resp.content if b.type == "text")
        else:
            from google import genai
            from google.genai import types

            resp, _ = gemini_generate(genai.Client(), settings.chat_model(), prompt,
                                      types.GenerateContentConfig(system_instruction=BRIEF))
            text = getattr(resp, "text", None) or ""
    except Exception as e:
        msg = str(e)
        if any(p in msg for p in KEY_PROBLEMS):
            return None, "Google rejected the API key (run: python -m copilot.cli --test-ai)"
        if ("429" in msg or "RESOURCE_EXHAUSTED" in msg or "rate limit" in msg.lower()) and "limit: 0" not in msg:
            return None, "free AI limit reached for this minute"
        return None, f"AI error: {msg[:160]}"
    text = " ".join(text.split()).strip("*` ")
    return (text[:400], "") if text else (None, "the AI returned nothing")
