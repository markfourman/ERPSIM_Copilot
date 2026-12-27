"""The chat layer: an AI model reads live numbers through the engine's tools and answers in plain words.

Default: Google Gemini (free tier, key from Google AI Studio). Option: Claude (paid API).
Advisory only. It never touches SAP; people type every action.
"""
from __future__ import annotations

import json
from typing import Callable

from . import alerts, bom, demand, market, money  # noqa: F401 - registers their tools
from .engine import TOOLS, snapshot

SYSTEM = """You are the ERPsim Co-pilot for a team playing the SAP ERPsim Manufacturing (muesli) game.
You advise; you never operate SAP and never say you did. The humans type every SAP action.

How to answer
- Each question comes with a live snapshot. Call the tools for anything more (today's to-do list, production,
  MD61 numbers, recipes, prices, stock, money, the market and rivals, game conditions, round 4). Never invent numbers.
- ME59N cannot pick: it converts ALL open purchase requisitions. Control buying through MD61 (whole batches) and MD01.
  Never tell the team to order a specific material quantity in ME59N.
- For any question about a past day or a trend ("was our stock ever above X?", "when did we run out?") call
  history_table: the snapshot only has today.
- Lead with the decision in one line. Then the exact inputs to type: transaction (MD61, MD01, ME59N, CO41, VK32, ZCS02, ZFB50, ZADS),
  material code (e.g. EE-F16), quantity or price per channel (10 / 12 / 14). Then one or two reasons with numbers. Then any risk.
- Be brief: a game day lasts about 45 seconds. Under ~120 words unless asked for detail. Plain language, no jargon.
- Live data beats memory. If they disagree, say so in one line.
- If a needed table is missing (for example marketing spend), say which OData table to load.
- Production orders should be whole 48,000 batches. The MD61 number = sold this round + stock + open orders + whole batches (use the demand_plan tool; 0 for products with no new batch).
- Never suggest a price move bigger than the tool's suggestion or below the floor, unless the team's memory has a rule
  for it (then say which rule).

The team's own memory (their strategy, rules and lessons) follows. Use it as their playbook.
<memory>
{memory}
</memory>

Summaries of the team's past games:
<history>
{history}
</history>
"""

SCHEMAS = {
    "price_advice": {"product": {"type": "string", "description": "Optional product name or code, e.g. F16"}},
    "capacity_vs_loan": {"amount": {"type": "number", "description": "Euros to compare, default 1000000"}},
}

RATE_LIMIT_MSG = ("The free AI limit for this minute is used up. Wait about a minute and ask again. "
                  "Every other tab keeps working.")

# Free-tier Gemini models to try, in order, if the chosen one is missing or not free on this key (Nov 2026).
GEMINI_FALLBACKS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.1-flash-lite", "gemini-flash-latest"]
MODEL_PROBLEMS = ("404", "NOT_FOUND", "not found", "is not supported", "limit: 0", "free tier", "FREE_TIER",
                  "PERMISSION_DENIED", "not available")
KEY_PROBLEMS = ("401", "UNAUTHENTICATED", "API_KEY_INVALID", "ACCESS_TOKEN_TYPE_UNSUPPORTED", "invalid authentication")


def key_message(msg: str) -> str:
    return ("Google rejected the key (401). Check that .env has GEMINI_API_KEY=<the whole key>, no spaces or quotes. "
            "New keys start with AQ. (normal since 2026). If it still fails, create a new key in a new project in "
            "AI Studio; run test_ai_key.cmd to check. Details: " + msg[:160])


def gemini_generate(client, model: str, contents, config):
    """generate_content with automatic fallback to another free model. Returns (response, model_used)."""
    last = None
    for m in [model] + [x for x in GEMINI_FALLBACKS if x != model]:
        try:
            return client.models.generate_content(model=m, contents=contents, config=config), m
        except Exception as e:  # noqa: BLE001 - we decide by message
            msg, last = str(e), e
            if not any(p in msg for p in MODEL_PROBLEMS) or any(p in msg for p in KEY_PROBLEMS):
                raise
    raise last


def test_ai(settings) -> dict:
    """Check the key and find a model that answers. Used by the Ask tab button and test_ai_key.cmd."""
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
        self.system = SYSTEM.format(memory=memory_text, history=history_text)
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
            self.client = genai.Client()  # reads GEMINI_API_KEY (or GOOGLE_API_KEY) from the environment
            decls = []
            for n, (_, d) in TOOLS.items():
                decl = {"name": n, "description": d}
                if SCHEMAS.get(n):
                    decl["parameters"] = {"type": "object", "properties": SCHEMAS[n]}
                decls.append(decl)
            self.config = types.GenerateContentConfig(system_instruction=self.system,
                                                      tools=[types.Tool(function_declarations=decls)])

    # ------------------------------------------------------------------ shared
    def _run_tool(self, state, name: str, args: dict):
        fn, _ = TOOLS.get(name, (None, None))
        if not fn:
            return {"error": f"unknown tool {name}"}
        allowed = SCHEMAS.get(name, {})
        args = {k: v for k, v in (args or {}).items() if k in allowed}
        try:
            return _jsonable(fn(state, **args))
        except Exception as e:  # report tool errors to the model instead of crashing
            return {"error": str(e)}

    def ask(self, question: str, max_steps: int = 6) -> dict:
        state = self.get_state()                       # fresh data for every question
        live = json.dumps(_jsonable(snapshot(state)))
        turn = f"{question}\n\n<live_snapshot>{live}</live_snapshot>"
        try:
            if self.provider == "claude":
                answer, calls = self._ask_claude(state, turn, max_steps)
            else:
                answer, calls = self._ask_gemini(state, turn, max_steps)
        except Exception as e:
            msg = str(e)
            if any(p in msg for p in KEY_PROBLEMS):
                return {"answer": key_message(msg), "tool_calls": []}
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "rate limit" in msg.lower():
                return {"answer": RATE_LIMIT_MSG, "tool_calls": []}
            return {"answer": f"The AI service returned an error: {msg[:300]}", "tool_calls": []}
        self.history.append((question, answer))
        return {"answer": answer, "tool_calls": calls}

    # ------------------------------------------------------------------ Gemini
    def _ask_gemini(self, state, turn: str, max_steps: int):
        T = self.types
        contents = []
        for q, a in self.history[-3:]:                 # short memory of the chat itself
            contents += [T.Content(role="user", parts=[T.Part(text=q)]), T.Content(role="model", parts=[T.Part(text=a)])]
        contents.append(T.Content(role="user", parts=[T.Part(text=turn)]))
        calls = []
        for _ in range(max_steps):
            resp, self.model = gemini_generate(self.client, self.model, contents, self.config)
            fcs = resp.function_calls or []
            if not fcs:
                return (getattr(resp, "text", None) or "").strip() or "(no answer)", calls
            contents.append(resp.candidates[0].content)  # keep the model's turn as-is (includes its call details)
            parts = []
            for fc in fcs:
                data = self._run_tool(state, fc.name, dict(fc.args or {}))
                calls.append(fc.name)
                text = json.dumps(data)
                payload = data if len(text) <= 20000 else {"result_text": text[:20000]}
                parts.append(T.Part.from_function_response(name=fc.name, response={"result": payload}))
            contents.append(T.Content(role="user", parts=parts))
        return "I needed too many steps. Ask a narrower question.", calls

    # ------------------------------------------------------------------ Claude (optional)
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


BRIEF = """You write the one-line daily brief for a team playing the SAP ERPsim Manufacturing (muesli) game.
A game day lasts under a minute, so it must be readable at a glance.
- One line, at most 35 words, starting with "Day N:".
- Most urgent first. Use the exact products, transactions, quantities and prices from the to-do list. Never invent numbers.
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
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if any(p in msg for p in KEY_PROBLEMS):
            return None, "Google rejected the API key (run test_ai_key.cmd)"
        if ("429" in msg or "RESOURCE_EXHAUSTED" in msg or "rate limit" in msg.lower()) and "limit: 0" not in msg:
            return None, "free AI limit reached for this minute"
        return None, f"AI error: {msg[:160]}"
    text = " ".join(text.split()).strip("*` ")
    return (text[:400], "") if text else (None, "the AI returned nothing")
