"""Single-assignment chat handoff for the local six-queue dashboard."""

import json
from contextlib import closing

from flask import request

from lab.output import candidate
from lab.v2.index import digest, require

from . import campaign, sweep
from .catalog import VERSION, connect, pin
from .runner import coordinator


@coordinator
def assignment(conn, *, live, config, submission=None):
    # The coordinator excludes live workers. A transaction also protects the
    # selection from concurrent CLI collection or a switch of active inventory.
    conn.execute("begin immediate" if submission else "begin")
    prepare = "In Setup & Pi, choose Build index & queues before manual review."
    require(conn.execute("select 1 from live").fetchone(), prepare)
    gen, manifest = pin(conn)
    raw = config.read_bytes()
    inventory = json.loads(raw)
    root = inventory.pop("root", None)
    require(
        digest([VERSION, inventory]) == gen,
        "The inventory differs from the index. " + prepare,
    )
    require(
        manifest.get("profile", {}).get("provider", "local") == "local",
        "Hosted inventories are read-only in the local dashboard.",
    )
    plans = {
        (name, links): sweep.plan_id(gen, links, name)
        for name in sweep.PASSES
        for links in (False, True)
    }
    require(
        conn.execute("select 1 from sqlite_master where name='sweep_plans'").fetchone(),
        prepare,
    )
    prepared = {
        r[0] for r in conn.execute("select id from sweep_plans where gen=?", (gen,))
    }
    require(prepared.issuperset(plans.values()), prepare)
    row = next(campaign.schedule(conn, plans, False), None)
    stale = "This assignment changed or was already reviewed. Reload to get the next prompt."
    if row is None:
        require(submission is None, stale)
        return {"message": "No pending assignments. Check Results for unresolved work."}

    prompt = sweep.render(conn, gen, row)
    # Bind the answer to the exact prompt, inventory and attempt shown in the
    # browser. The client never selects database rows or supplies a file path.
    ticket = digest([gen, root, row["plan"], row["job"], row["tries"], prompt])
    if submission is None:
        name, links = next(key for key, plan in plans.items() if plan == row["plan"])
        return {
            "ticket": ticket,
            "generation": gen,
            "prompt": prompt,
            "pass": name,
            "scope": "links" if links else "source",
            **{key: row[key] for key in ("path", "first", "last", "job")},
        }

    require(submission["ticket"] == ticket, stale)
    reply = submission["answer"]
    require(isinstance(reply, str), "Paste the JSON reply as text.")
    answer = candidate(reply)
    require(
        answer, "Paste one JSON object with a verdict, without Markdown or extra text."
    )
    value = sweep.validate(answer, row)
    verdict = value["verdict"]
    require(
        verdict != "incomplete",
        f"Check the summary, findings and citation. Use a line number from {row['first']} to {row['last']} and follow the format in the prompt.",
    )
    require(config.read_bytes() == raw, stale)
    sweep.save(
        conn, row, prompt, {**value, "manual": True, "metered": False}, begin=True
    )
    return {"verdict": verdict, "findings": len(value["findings"])}


def register(app, db, config, ops):
    @app.get("/manual")
    def manual_page():
        return PAGE

    @app.post("/manual/next")
    @app.post("/manual/answer")
    def manual_assignment():
        body = request.get_json()
        saving = request.path == "/manual/answer"
        fields = {"ticket", "answer"} if saving else set()
        require(
            isinstance(body, dict) and set(body) == fields,
            "Invalid manual review request.",
        )
        with ops.idle(), closing(connect(db)) as conn:
            return assignment(
                conn, live=True, config=config, submission=body if saving else None
            )


PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Manual review · Trace</title>
  <link rel="stylesheet" href="/console.css">
  <style>
    main { margin: auto; max-width: 1050px }
    header { justify-content: space-between }
    textarea { width: 100%; resize: vertical; border: 1px solid var(--line);
      padding: 14px; border-radius: 8px; color: var(--ink); display: block; margin: 12px 0 }
    #prompt { background: var(--dark); color: #e3f7f0 }
    #target { margin-bottom: 12px }
    #status.warn { background: #fff3e5; border-color: #ffdaab; color: #96390e }
  </style>
</head>
<body>
<main>
  <header>
    <a href="/">← Trace overview</a>
    <div class="flex"><a href="/#setup">Setup &amp; Pi</a><a href="/#results">View results</a></div>
  </header>
  <div class="headline">
    <div>
      <h1>Manual review</h1>
      <p>Review one pending assignment from the six queues. Trace makes no model calls here.</p>
    </div>
    <button class="primary" id="next" hidden>Next assignment</button>
  </div>
  <noscript>Enable JavaScript to load an assignment.</noscript>
  <div id="status" class="notice" role="status" tabindex="-1">Loading assignment…</div>
  <div id="review" hidden>
    <article>
      <div class="spread">
        <h2>1. Review the prompt</h2>
        <button id="copy">Copy prompt</button>
      </div>
      <div id="target" class="mono"></div>
      <p>This prompt contains source code. Use a fresh approved chat with tools off and keep the review inside your work environment.</p>
      <textarea class="mono" id="prompt" rows="10" readonly aria-label="Review prompt" spellcheck="false"></textarea>
    </article>
    <article>
      <h2>2. Paste the answer</h2>
      <p>Use the JSON object only, without Markdown fences. A saved answer becomes an unmetered attempt in this queue.</p>
      <label for="reply">JSON reply</label>
      <textarea class="mono" id="reply" rows="6" spellcheck="false" autocomplete="off"></textarea>
      <button id="save" class="primary" disabled>Save answer</button>
    </article>
  </div>
</main>
<script>
const byId = id => document.getElementById(id);
const statusBox = byId("status"), review = byId("review"), next = byId("next");
const reply = byId("reply"), save = byId("save"), promptBox = byId("prompt");
let ticket;
function message(text, warn = false) {
  statusBox.classList.toggle("warn", warn);
  statusBox.textContent = text;
  statusBox.focus();
}
async function post(action, body) {
  const response = await fetch("/manual/" + action, {
    method: "POST", headers: {"X-Trace": "local", "Content-Type": "application/json"},
    body: JSON.stringify(body)
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "Request failed. Check the local server and reply size.");
  return result;
}
async function load() {
  next.hidden = true;
  review.hidden = true;
  message("Loading assignment…");
  try {
    const data = await post("next", {});
    if (!data.ticket) return message(data.message);
    ticket = data.ticket;
    promptBox.value = data.prompt;
    reply.value = "";
    save.disabled = true;
    byId("target").textContent = data.path + " · lines " + data.first + "–" + data.last;
    review.hidden = false;
    message(data.pass[0].toUpperCase() + data.pass.slice(1) + " · " + data.scope +
      " · assignment " + data.job + " · inventory " + data.generation.slice(0, 10));
  } catch (e) {
    message(e.message, true);
    next.hidden = false;
  }
}
next.onclick = load;
byId("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(promptBox.value);
    message("Prompt copied. Paste it into a fresh approved chat.");
  } catch {
    message("The browser could not copy automatically. Copy the selected prompt with your keyboard.", true);
    promptBox.focus();
    promptBox.select();
  }
};
reply.oninput = () => { save.disabled = !reply.value.trim() };
save.onclick = async () => {
  save.disabled = true;
  reply.readOnly = true;
  try {
    const data = await post("answer", {ticket, answer: reply.value});
    const detail = {
      clean: "This assignment counts toward coverage.",
      uncertain: "The assignment remains outstanding.",
      bug: "Check each candidate independently before escalation."
    };
    review.hidden = true;
    promptBox.value = reply.value = "";
    next.hidden = false;
    message("Saved as " + data.verdict + ". " + detail[data.verdict] +
      " To inspect the record, open View results and select Attempted assignments.");
  } catch (e) {
    message(e.message, true);
    save.disabled = false;
  } finally {
    reply.readOnly = false;
  }
};
load();
</script>
</body>
</html>"""
