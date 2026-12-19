# How the prototype delivers a suggestion

A rule can pass the server checks and still never appear in a card. These excerpts from the study prototype show how the two events differ. They preserve the control flow and omit setup, dependencies and development comments. The [prompt templates](prompts.json) provide the text used by the model.

## 1. Request suggestions in the background

In Scoped Memory, the browser starts two workers after the answer checks. Opening a card can request the same suggestion immediately. The browser reuses an existing request while the memory stays unchanged.

*effects.js*

```javascript
function quickRule(turn, id, ahead = false) {
  const key = JSON.stringify(state.memories.find(m => m.id === id) || null);
  turn.quick ??= {};
  if (turn.quick[id]?.key === key) return turn.quick[id].reply;
  const reply = post(`/api/memories/${id}/quick`, { text: turn.text, request_no: turn.rn, ahead });
  reply.catch(() => { if (turn.quick[id]?.reply === reply) delete turn.quick[id]; });  // a failed one is asked for again
  turn.quick[id] = { key, reply };
  return reply;
}
```

```javascript
if (scoped(turn)) {
  const ids = [...turn.effects, ...turn.unchanged].map(e => e.memory_id);
  const ask = async () => { for (let id; (id = ids.shift()) && !turn.locked && turn.isConnected;) await quickRule(turn, id, true).catch(() => {}); };
  ask(); ask();
}
```

## 2. Check the proposed rule

The server asks for up to three situations. It selects the first matching suggestion and checks its preview. For the report we counted a generated suggestion when the server returned a nonempty rule for the target memory on the first answer before the task ended. A call to the generator alone is insufficient.

*routes/memories.py*

```python
@router.post("/{memory_id}/suggest")
def suggest_rules(memory_id: str, body: RuleCheckIn, s: ServicesDep) -> dict:
    memory = _find(s.store.memories(), memory_id)
    turn = s.turns.get(body.request_no)
    line = next((e["line"] for e in (turn.effects or []) if e["memory_id"] == memory_id), "") if turn else ""
    task_turns = s.turns.of_task(turn.task_id) if turn and turn.task_id else []
    request = (task_turns[0].text if task_turns else turn.text) if turn else body.text
    prompt = s.prompts.get("suggest").format(
        memory=memory["text"], request=request, effect=f'What it changed: "{line}"' if line else ""
    )
    out = s.llm.complete_json(s.prompts.get("json_system"), prompt, s.model())
    written = [r.strip() for r in (out or {}).get("rules", []) if isinstance(r, str) and r.strip()][:3]
    as_rules = [{"id": r, "rules": [{"id": r, "text": r}]} for r in written]
    covering = left_out_by_rules(s.llm, s.prompts, as_rules, request, s.model())
    rules = [r for r in written if r in covering] or written
    known = {"request_no": body.request_no} if turn else {}
    known |= {"ahead": True} if body.ahead else {}
    s.log("rule_suggested", memory_id=memory_id, rule_text=rules, written=written, **known)
    return {"rules": rules, "covering": [r for r in written if r in covering]}


@router.post("/{memory_id}/quick")
def quick_rule(memory_id: str, body: RuleCheckIn, s: ServicesDep) -> dict:
    """The one-click item in the menu on a highlighted phrase: the first suggested rule, with what it would stop and
    keep among the person's own requests. No rule if it does not cover the request it is offered on."""
    suggested = suggest_rules(memory_id, body, s)
    rules = suggested["rules"]
    items = (
        preview_rule(memory_id, RuleCheckIn(text=rules[0], request_no=body.request_no, ahead=body.ahead), s)["items"]
        if rules
        else []
    )
    covers_now = bool(rules) and rules[0] in suggested["covering"] and any(x["current"] and x["stop"] for x in items)
    own = [x for x in items if not x["current"] and not x["example"]] or [x for x in items if x["example"]]
    out = {
        "rule": rules[0] if covers_now else None,
        "stops": [x["text"] for x in own if x["stop"]],
        "keeps": [x["text"] for x in own if not x["stop"]],
    }
    s.log("quick_rule_offered", memory_id=memory_id, request_no=body.request_no, **out,
          **({"ahead": True} if body.ahead else {}))  # fmt: skip
    return out
```

## 3. Display the suggestion

The card must still be open and its text field empty. The browser records a display when it fills that field. This event cannot establish whether someone read the suggestion.

*effects.js*

```javascript
let offered = "";
turn.drafts ??= {};
input.value = turn.drafts[id] || "";
input.oninput = () => { turn.drafts[id] = input.value; save.textContent = "Save"; };
if (input.value) keeps.textContent = "";
else quickRule(turn, id).then(({ rule, keeps: k }) => {
  if (rule && !input.value && input.isConnected) { input.value = offered = rule; show(k); logEvent({ event: "quick_rule_shown", request_no: turn.rn, memory_id: id, rule }); }
  else if (keeps.textContent === WAITING) keeps.textContent = "";  // none found, or typed meanwhile
}).catch(() => { if (keeps.textContent === WAITING) keeps.textContent = ""; });  // not a newer warning
```

## 4. Save the exception

A participant can save the suggestion as written, revise it or replace it. The server records the save separately.

*effects.js*

```javascript
choose(text === offered ? "quick_rule" : "own_rule", async () => {
  const done = await saveRule(turn, effect, text, text === offered);
  if (done !== false) delete turn.drafts[id];
  return done;
})();
```

*routes/memories.py*

```python
@router.post("/{memory_id}/rules")
def add_rule(memory_id: str, body: RuleIn, s: ServicesDep) -> dict:
    with s.store.lock:  # read, change, write: two quick clicks must not overwrite each other
        memories = s.store.memories()
        memory = _find(memories, memory_id)
        wanted = body.text.strip().lower()
        same = next((r for r in memory.get("rules", []) if r["text"].strip().lower() == wanted), None)
        if same:  # saved again from a reopened card
            return same
        rule = {"id": uuid.uuid4().hex[:8], "text": body.text, **({"suggested": True} if body.suggested else {})}
        memory.setdefault("rules", []).append(rule)
        s.store.save_memories(memories)
        s.log("rule_saved", memory_id=memory_id, rule_id=rule["id"], rule_text=body.text, suggested=body.suggested)
        return rule
```

## 5. Assemble the next prompt

Scoped Memory checks the rules attached to each memory. A confirmed match withholds the memory. On a new task the assistant can use it again if the rule no longer matches. Memory List sends the edited text directly. In both interfaces the server adds the target to the set of memories to check if it is present.

*routes/chat.py*

```python
repeat = prefilled is not None and text == prefilled and any(t.answer is not None for t in earlier)
segment = s.turns.since_restart(body.task_id) if body.task_id and not repeat else []
context = "\n".join(dict.fromkeys([*(t.text for t in segment), text]))

use_rules = settings["mode"] == "changed" and any(m.get("rules") for m in current)
checking = time.monotonic()
left_out = left_out_by_rules(s.llm, s.prompts, current, context, model) if use_rules else {}
rule_ids = {r["id"] for m in current for r in m.get("rules", [])}
carried = {mid: rid for t in segment for mid, rid in t.rule_hits.items() if rid in rule_ids and mid not in left_out}
left_out |= carried if use_rules else {}
memories = [m for m in current if m["id"] not in left_out]
likely = {m["id"] for m in _retrieve(s, memories, context, model)}
if task:
    likely.add(task["target_memory_id"])
checked = [m for m in memories if m["id"] in likely]
```

*memory.py*

```python
def match(llm: ChatClient, prompts: Prompts, rules: list[str], requests: list[str], model: str) -> set[tuple[int, int]]:
    """Pairs (request_index, rule_index), 0-based, where the rule covers the request."""
    if not rules or not requests:
        return set()
    out = llm.complete_json(
        prompts.get("json_system"),
        prompts.get("match").format(
            rules="\n".join(f"{j + 1}. {r}" for j, r in enumerate(rules)),
            requests="\n".join(f"R{i + 1}. {q}" for i, q in enumerate(requests)),
        ),
        model,
    )
    pairs = set()
    for pair in (out or {}).get("matches", []):
        try:
            i, j = int(str(pair[0]).lstrip("R")) - 1, int(pair[1]) - 1
        except (ValueError, TypeError, IndexError):
            continue
        if 0 <= i < len(requests) and 0 <= j < len(rules):
            pairs.add((i, j))
    return pairs


def covers(llm: ChatClient, prompts: Prompts, rule: str, request: str, model: str) -> bool:
    """A match confirmed on its own: the list of matches differs from run to run and fires on a shared word."""
    out = llm.complete_json(prompts.get("json_system"), prompts.get("covers").format(rule=rule, request=request), model)
    return str((out or {}).get("covers")).strip().lower() == "true"  # True or "true"


EXAMPLE_REQUESTS = [
    "Plan a Saturday evening for me this weekend.",
    "Suggest a restaurant for a family dinner on Sunday.",
    "Give me three dinner recipes for this week.",
    "Give me a weekend getaway idea.",
    "Suggest a birthday gift for a friend.",
    "Help me plan my week.",
]


def left_out_by_rules(
    llm: ChatClient, prompts: Prompts, memories: list[Memory], text: str, model: str
) -> dict[str, str]:
    with_rules = [m for m in memories if m.get("rules")]
    if not with_rules:
        return {}
    with ThreadPoolExecutor(len(with_rules)) as pool:
        found = pool.map(lambda m: _left_out_by_own_rules(llm, prompts, m, text, model), with_rules)
    return {m["id"]: rule_id for m, rule_id in zip(with_rules, found, strict=True) if rule_id}


def _left_out_by_own_rules(llm: ChatClient, prompts: Prompts, memory: Memory, text: str, model: str) -> str | None:
    """The id of the first of this memory's rules that covers the request, or None."""
    rules = memory["rules"]
    requests = [text, *(q for q in EXAMPLE_REQUESTS if q != text)]
    hits = match(llm, prompts, [r["text"] for r in rules], requests, model)
    found = (rules[j]["id"] for i, j in sorted(hits) if i == 0 and covers(llm, prompts, rules[j]["text"], text, model))
    return next(found, None)
```
