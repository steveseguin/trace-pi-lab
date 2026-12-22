"use strict";
const $ = (id) => document.getElementById(id);
const fmt = (n) => (n == null ? "—" : n.toLocaleString("en-US"));
const percent = (n, d) => (d ? ((100 * n) / d).toFixed(1) + "%" : "—");
const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
const queueName = (q) => cap(q.pass) + " · " + q.scope;
const elapsed = (t, end) => Math.max(0, Math.round((end || Date.now() / 1000) - t)) + " s";
const active = () => ["running", "pausing"].includes(job?.state);
const directWorker = () => $("local-worker").value === "direct";
const workerName = () => directWorker() ? "Direct API" : "Pi";
let report,
  profile,
  job,
  current,
  latestPage,
  inventory = [],
  pageStack = [],
  offset = 0,
  pageId = 0,
  loading = false,
  saving = false;
const screens = {
  overview: ["Review overview", "Full review coverage and activity for the current inventory."],
  activity: ["Processing", "Follow dashboard workers and set limits for your next batch."],
  results: ["Results", "Inspect findings, unanswered work and the evidence behind each review."],
  guide: ["Application guide", "Follow the code, check stated intent and review Pi’s notes."],
  leads: ["Findings Lab", "Check existing reports, compare independent reviews and record reproducible bugs."],
  source: [
    "Source explorer",
    "Inspect the reviewed code, jump to cited lines and compare answers to the same prompt.",
  ],
  inventory: [
    "Coverage",
    "Review the scope of each pass and the revisions included in this index.",
  ],
  models: [
    "Model performance",
    "Compare recorded workload and explore controlled benchmark results.",
  ],
  setup: [
    "Setup & Pi",
    "Configure local inference and prepare an inventory without starting a review.",
  ],
};
function node(tag, text, cls) {
  const item = document.createElement(tag);
  if (text != null) item.textContent = String(text);
  if (cls) item.className = cls;
  return item;
}
function box(cls, ...children) {
  const d = node("div", null, cls);
  d.append(...children);
  return d;
}
function set(id, ...children) {
  $(id).replaceChildren(...children);
}
function para(t) {
  return node("p", t);
}
function kv(k, v) {
  return box("kv", node("span", k), node("b", v));
}
function empty(t) {
  return box("empty", t);
}
function chip(t, cls = "") {
  return node("span", t, "chip " + cls);
}
function button(t, fn, cls = "") {
  const b = node("button", t, cls);
  b.type = "button";
  b.onclick = wrap(fn);
  return b;
}
function link(t, href) {
  const a = node("a", t);
  a.href = href;
  return a;
}
function table(head, rows) {
  const t = node("table"),
    header = t.createTHead().insertRow(),
    body = t.createTBody();
  head.forEach((k) => {
    const th = node("th");
    th.append(k);
    header.append(th);
  });
  for (const fields of rows) {
    const row = body.insertRow();
    for (const item of fields) row.insertCell().append(item ?? "—");
  }
  return box("scroll", t);
}
function showError(e) {
  $("error").hidden = false;
  $("error").textContent = e.message || String(e);
  $("sync").textContent = "Check connection or settings";
  $("sync").className = "stale";
  $("error").scrollIntoView({ block: "nearest" });
}
function wrap(fn) {
  return async (e) => {
    try {
      await fn(e);
    } catch (error) {
      showError(error);
    }
  };
}
async function api(path, body) {
  const res = await fetch(
    path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Trace": "local" },
          body: JSON.stringify(body),
        },
  );
  const parsed = await res.json().catch(() => null);
  if (!res.ok || !parsed)
    throw Error(
      parsed?.error ||
        "Could not load " +
          path.split("?")[0] +
          " (HTTP " +
          res.status +
          "). Check the console server.",
    );
  return parsed;
}
function download(value, name) {
  const a = node("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }),
  );
  a.download = "trace-" + name + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function modal(title, ...parts) {
  set("dialog-title", title);
  set("details", ...parts);
  if (!$("dialog").open) $("dialog").showModal();
  $("dialog").scrollTop = 0;
}
function fileList(title, description, paths, ...actions) {
  const field = node("input");
  field.type = "search";
  field.placeholder = "Search by repository or path";
  field.setAttribute("aria-label", field.placeholder);
  const output = box("");
  function filter() {
    const term = field.value.toLowerCase(),
      found = paths.filter(([p]) => p.toLowerCase().includes(term));
    output.replaceChildren(
      para(
        fmt(found.length) + " matching files" + (found.length > 100 ? " · first 100 shown" : ""),
      ),
      ...found.slice(0, 100).map(([path, label]) => kv(path, label)),
    );
  }
  field.oninput = filter;
  filter();
  modal(title, para(description), ...actions, field, output);
}
function switchView() {
  const name = location.hash.slice(1);
  if (current === "source" && name !== "source") explorer.leave();
  current =
    Object.hasOwn(screens, name) && !(["source", "leads", "guide"].includes(name) && report?.example) ? name : "overview";
  document.querySelectorAll("main>section").forEach((s) => (s.hidden = s.id !== current));
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.hash === "#" + current) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  const [title, description] = screens[current];
  set("title", title);
  set("location", title);
  set("subtitle", description);
  document.title = "Trace · " + title;
  $("export").hidden = current === "guide";
  $("guide-download").hidden = current !== "guide" || !report?.generation;
  $("manage").hidden = current !== "overview" || !profile;
  if (report) loadView().catch(showError);
  window.scrollTo(0, 0);
}
function selectedInventory(id) {
  return report.history.find((h) => h.generation === ($(id).value || report.generation));
}
function checkFilter(m, models) {
  const worker = m.worker + "-check";
  if (!models.some((other) => other !== m && other.worker === m.worker && other.checks))
    return worker;
  return JSON.stringify([worker, m.model, m.effort || ""]);
}
function populateQueues() {
  const inventory = selectedInventory("result-gen");
  const queues = inventory?.queues || [];
  const reviewer = $("result-by");
  const selected = reviewer.value;
  for (const option of reviewer.querySelectorAll("[data-checker]")) option.remove();
  for (const m of inventory?.models || []) {
    if (!m.checks || !m.worker) continue;
    const value = checkFilter(m, inventory.models);
    if (!value.startsWith("[")) continue;
    const option = new Option("Check · " + modelName(m), value);
    option.dataset.checker = m.model;
    option.dataset.effort = m.effort || "";
    option.dataset.worker = m.worker + "-check";
    reviewer.add(option);
  }
  if ([...reviewer.options].some((o) => o.value === selected)) reviewer.value = selected;
  const old = $("queue").value;
  set(
    "queue",
    new Option("All queues", ""),
    ...queues.map((q) => new Option(queueName(q), q.plan)),
  );
  if (queues.some((q) => q.plan === old)) $("queue").value = old;
}
function selectResults(generation, kind, plan = "") {
  $("result-gen").value = generation === report.generation ? "" : generation;
  populateQueues();
  $("kind").value = kind;
  $("queue").value = plan;
  $("result-search").value = "";
  $("result-by").value = "";
}
function modelName(m) {
  const worker = { direct: "Direct API", pi: "Pi" }[m.worker];
  return m.model + (m.effort ? " · " + m.effort : "") + (worker ? " · " + worker : "");
}
function stats() {
  scorecard();
  const { inventory: i, totals: t, queues, history } = report;
  const complete = queues.length === 6 && queues.every((q) => q.prepared);
  set("pin", report.generation?.slice(0, 12) || "No index yet");
  set("badge", t.candidates ? fmt(t.candidates) : "");
  const entries = [
    [
      "Answered",
      percent(t.answered, t.assignments),
      fmt(t.answered) + " / " + fmt(t.assignments) + " assignments",
    ],
    [
      "Outstanding",
      fmt(t.outstanding),
      complete ? "Across all six queues" : "Prepared queues only",
    ],
    [
      "Candidates",
      fmt(t.candidates),
      fmt(report.models.reduce((n, m) => n + m.confirmed, 0)) +
        " confirmed · " +
        fmt(t.checks) +
        " checks",
    ],
    [
      "Reported tokens",
      tokenTotal(t),
      fmt(t.attempts) + " attempts · " + fmt(t.unmetered) + " unmetered",
    ],
  ];
  set(
    "stats",
    ...entries.map(([label, num, sub]) =>
      box("stat", node("small", label), node("strong", num), node("span", sub)),
    ),
  );
  const configChanged = profile && profile.generation !== report.generation;
  $("export").hidden = current === "guide";
  $("guide-download").hidden = current !== "guide" || !report?.generation;
  $("manage").hidden = current !== "overview" || !profile;
  const configured = profile && complete && !configChanged;
  const [destination, action] = !configured
    ? ["#setup", "Open setup →"]
    : profile.provider !== "local"
      ? ["#results", "View results →"]
      : profile.model
        ? ["#activity", "Run reviews →"]
        : ["manual", "Manual review ↗"];
  $("manage").href = destination;
  $("manage").textContent = action;
  $("manual").hidden = !configured || profile.provider !== "local";
  const next = $("next");
  next.replaceChildren();
  if (!report.example && (!complete || configChanged || !profile?.model)) {
    const message = !report.generation
      ? "No inventory indexed yet. Review the file list in Setup & Pi, then build the index and queues."
      : configChanged
        ? "The saved inventory differs from this index."
        : !complete
          ? "Some queues have not been prepared."
          : "Offline review mode. Inspect the source in Results → All assignments, or copy a prompt from Manual review into approved chat.";
    next.append(
      box(
        "notice spread",
        message,
        link(
          configured ? "Check coverage →" : "Setup & Pi →",
          configured ? "#inventory" : "#setup",
        ),
      ),
    );
  }
  const meter = (q) => {
    const m = node("progress");
    m.max = q.total || 1;
    m.value = q.answered;
    m.setAttribute("aria-label", queueName(q));
    return m;
  };
  const queueButton = (q) =>
    button(
      queueName(q),
      () => {
        selectResults(report.generation, "ledger", q.plan);
        location.hash = "results";
      },
      "queue-link",
    );
  set(
    "queues",
    queues.length
      ? table(
          ["Queue", "Answered", "Progress", "Share"],
          queues.map((q) => [
            queueButton(q),
            q.prepared ? fmt(q.answered) + " / " + fmt(q.total) : "Not built",
            meter(q),
            percent(q.answered, q.total),
          ]),
        )
      : empty("Build the index in Setup to see the review queues."),
  );
  set(
    "breakdown",
    queues.length
      ? table(
          ["Queue", "Total", "Clean", "Flagged", "Uncertain", "Pending", "Other open"],
          queues.map((q) => {
            const s = q.states;
            return [
              queueButton(q),
              q.prepared ? fmt(q.total) : "—",
              ...["clean", "bug", "uncertain", "pending"].map((k) => fmt(s[k] || 0)),
              fmt(q.total - q.answered - (s.uncertain || 0) - (s.pending || 0)),
            ];
          }),
        )
      : empty("No queues prepared."),
  );
  set(
    "exclusions",
    fmt(i.excluded) +
      " excluded paths · " +
      fmt(i.parseErrors) +
      " parse failures · " +
      fmt(i.unknownDeployments) +
      " unknown deployments. Exported inventories only know declared paths. Inclusion alone does not establish deployment.",
  );
  $("coverage-files").hidden = report.example || !(i.excluded || i.parseErrors);
  set(
    "scope",
    kv("Repositories", fmt(i.repositories)),
    kv("Files", fmt(i.files)),
    kv("Lines", fmt(i.lines)),
    kv("Index time", fmt(i.seconds) + " s"),
    kv("Java examples", i.contracts ? "Enabled" : "Off"),
  );
  for (const id of ["map-gen", "result-gen"]) {
    const old = $(id).value;
    set(
      id,
      ...history
        .slice()
        .sort((a, b) => Number(b.current) - Number(a.current))
        .map(
          (h) =>
            new Option(
              (h.current ? "Current" : "Saved") +
                " · " +
                modelName(h) +
                " · " +
                h.generation.slice(0, 8),
              h.current ? "" : h.generation,
            ),
        ),
    );
    if (history.some((h) => h.generation === old && !h.current)) $(id).value = old;
  }
  $("result-gen").hidden = report.example || history.length < 2;
  $("source-nav").hidden = report.example;
  $("leads-nav").hidden = report.example;
  $("guide-nav").hidden = report.example;
  $("source-coverage").hidden = report.example || !report.generation;
  populateQueues();
  set(
    "line-coverage",
    ...queues
      .filter((q) => q.scope === "source")
      .map((q) => {
        const bar = node("progress");
        bar.max = i.lines || 1;
        bar.value = q.linesReviewed || 0;
        bar.setAttribute("aria-label", cap(q.pass) + " line coverage");
        return box(
          "coverage-row",
          button(cap(q.pass), () => explorer.open(report.generation, q.pass), "queue-link"),
          bar,
          node(
            "span",
            q.prepared
              ? fmt(q.linesReviewed) +
                  " / " +
                  fmt(i.lines) +
                  " · " +
                  percent(q.linesReviewed, i.lines)
              : "Not built",
          ),
        );
      }),
  );
  const comparisons = history.flatMap((h) =>
    h.models.map((m) => [
      box(
        "",
        node("b", modelName(m)),
        node(
          "div",
          m.provider + " · " + h.generation.slice(0, 8) + (h.current ? " · current" : ""),
          "subtle",
        ),
      ),
      fmt(m.answered) + " / " + fmt(m.attempts - m.checks),
      fmt(m.flagged),
      fmt(m.candidates),
      fmt(m.confirmed),
      fmt(m.confirmedLocations),
      fmt(m.dismissed),
      tokenTotal(m),
      report.example
        ? ""
        : button(
            "Inspect →",
            () => {
              selectResults(h.generation, m.candidates ? "findings" : "activity");
              $("result-by").value = m.manual ? "manual"
                : m.worker && m.checks && !m.reviewAttempts ? checkFilter(m, h.models)
                : m.worker || "model";
              location.hash = "results";
            },
            "queue-link",
          ),
    ]),
  );
  set(
    "model-compare",
    comparisons.length
      ? table(
          [
            "Model / inventory",
            "Answered / tries",
            "Flagged",
            "Claims",
            "Confirmed",
            "Sites",
            "Dismissed",
            "Tokens",
            "",
          ],
          comparisons,
        )
      : empty("Run a review or save a manual answer to compare models."),
  );
  const models = report.models;
  set(
    "model-tokens",
    ...(!models.length
      ? []
      : [
          node("h3", "Token breakdown"),
          table(
            ["Model", "Input", "Cache read", "Cache write", "Output", "Reasoning", "Unmetered"],
            models.map((m) => [
              modelName(m),
              ...[
                m.inputTokens,
                m.cached,
                m.cacheWriteTokens,
                m.outputTokens,
                m.reasoningTokens,
                m.unmetered,
              ].map(fmt),
            ]),
          ),
          para(
            "Cache reads and writes are reported separately from input. Reasoning is part of output. An asterisk marks partial totals. Missing values appear as a dash.",
          ),
        ]),
  );
  set(
    "model-usage",
    models.length
      ? table(
          [
            "Model",
            "Provider",
            "Attempts",
            "Checks",
            "Candidates",
            "Tokens",
            "Mean time",
            "CPU (s)",
            "Peak RSS (MiB)",
            "Peak PSS (MiB)",
          ],
          models.map((m) => [
            modelName(m),
            m.provider,
            fmt(m.attempts),
            fmt(m.checks),
            fmt(m.candidates),
            tokenTotal(m),
            m.meanSeconds == null ? "—" : fmt(m.meanSeconds) + " s",
            fmt(m.cpuSeconds),
            fmt(m.peakRssMiB),
            fmt(m.peakPssMiB),
          ]),
        )
      : empty("No six-queue attempts are recorded for this inventory."),
    para(
      "CPU adds worker time. Peak RSS counts resident memory for one worker. Linux also reports PSS, which divides shared memory among processes. Samples exclude the model server.",
    ),
  );
  set(
    "history",
    history.length
      ? table(
          ["Inventory", "Profile", "Files", "Attempts", "Manual", "Candidates", "Tokens"],
          history.map((h) => [
            chip(
              h.generation.slice(0, 9) + (h.current ? " · current" : ""),
              h.current ? "good" : "",
            ),
            h.model + (h.effort ? " · " + h.effort : ""),
            fmt(h.files),
            fmt(h.attempts),
            fmt(h.manual),
            fmt(h.candidates),
            fmt(h.tokens),
          ]),
        )
      : empty("The first successful build will appear here."),
  );
  renderArchive();
}
function renderJob() {
  const j = job,
    running = active(),
    status = j?.state || "idle";
  const live = report.example ? "Snapshot" : cap(status);
  set("run-state", chip(live, running ? "good dot" : status === "failed" ? "attention" : ""));
  const outcomes = {
    refresh: "Index and six queues built",
    prepare: "Six queues prepared",
    audit: "All six queues passed the coverage audit",
  };
  const why = {
    count: "Assignment limit reached",
    deadline: "Time limit reached",
    budget: "Token budget or reservation limit reached",
    paused: "New assignments paused",
    "batch exhausted": "No more eligible assignments",
  };
  const activity = j
    ? j.error || (running ? j.stage : outcomes[j.action] || why[j.stop] || j.stop || status)
    : report.example
      ? "Archived public results. No workers are running here."
      : "No batch started from this server session.";
  const model = report.history.find((h) => h.current)?.model;
  set(
    "now",
    para(activity),
    kv("Active workers", fmt(j?.active.length || 0)),
    kv("Indexed model", model || "—"),
  );
  $("handoff").hidden = !j || status !== "done";
  if (j && status === "done") {
    const handoff =
      j.action === "audit"
        ? [
            para(
              "The audit checks file and link coverage. It does not call a model. Zero prompt hashes is normal before any reviews.",
            ),
            profile?.model
              ? button("Review launch settings ↓", () => $("schedule").scrollIntoView())
              : link("Start a manual review ↗", "manual"),
          ]
        : j.action === "leads"
          ? [link("Inspect imported cases →", "#leads"), fmt(j.reused || 0) + " reused · " + fmt(j.remaining) + " calls remaining"]
        : j.action === "run"
          ? [link("Inspect attempts →", "#results")]
          : [link("Next, audit coverage →", "#inventory")];
    if (j.action === "run")
      handoff[0].onclick = () => {
        $("kind").value = "activity";
        $("queue").value = "";
      };
    set("handoff", box("notice spread", ...handoff));
  }
  $("session").hidden = !j || (!running && status !== "failed" && current === "activity");
  if (j) {
    $("session").className = status;
    set(
      "session",
      node("b", cap(status)),
      activity,
      elapsed(j.started, j.finished),
      link("View processing →", "#activity"),
    );
  }
  set(
    "live",
    ...(j
      ? [
          box(
            "notice spread",
            node("b", cap(status) + " · " + activity),
            elapsed(j.started, j.finished) +
              " · " +
              fmt(j.attempted) +
              " attempts · " +
              fmt(j.tokens) +
              " tokens",
          ),
        ]
      : []),
  );
  set(
    "workers",
    ...(j?.active.length
      ? j.active.map((r) => kv(queueName(r) + " · " + r.path + " L" + r.first, elapsed(r.started)))
      : [empty(running ? j.stage : "No active dashboard workers.")]),
  );
  set(
    "recent",
    ...(j?.recent.length
      ? j.recent.map((r) =>
          kv(
            queueName(r) +
              " · " +
              r.path +
              " L" +
              r.first +
              " · " +
              (r.error || r.status || r.verdict),
            r.verdict + " · " + fmt(r.tokens) + " tokens · " + fmt(r.seconds) + " s",
          ),
        )
      : [
          para(
            "The last 32 completions in a dashboard batch appear here. Historical attempts are saved under Results.",
          ),
        ]),
  );
  set(
    "audit",
    ...(j?.audit.length
      ? [
          node("h3", "Coverage audit"),
          ...j.audit.map((a) =>
            kv(
              queueName(a),
              (a.scope === "source"
                ? fmt(a.regions) + " regions"
                : fmt(a.proposedLinks) + " proposed links") +
                " · " +
                fmt(a.promptHashesChecked) +
                " prompt hashes · " +
                fmt(a.challengeHashesChecked) +
                " reviewer checks",
            ),
          ),
        ]
      : []),
  );
  $("pause").hidden = !["run", "leads"].includes(j?.action) || status !== "running";
  if (!profile) return;
  for (const b of document.querySelectorAll("[data-action]")) {
    b.hidden =
      b.dataset.action === "prepare" &&
      (!report.generation ||
        report.generation !== profile.generation ||
        report.queues.every((q) => q.prepared));
    b.disabled = running || saving || (!report.generation && b.dataset.action !== "refresh");
  }
  $("save").disabled = running || saving || profile.provider !== "local";
  $("selfcheck").disabled = running || saving || !profile.available;
  const dirty =
    $("model").value.trim() !== profile.model ||
    Number($("port").value) !== profile.port ||
    ($("context-window").valueAsNumber || null) !== profile.contextWindow ||
    $("contracts").checked !== profile.contracts;
  if (dirty) document.querySelector('[data-action="refresh"]').disabled = true;
  set(
    "build-help",
    dirty
      ? "Save your changes before building."
      : report.generation === profile.generation
        ? "This inventory is indexed. Rebuild to check the same pinned revisions."
        : "Build after you approve the selected files.",
  );
  const reason =
    profile.provider !== "local"
      ? "Hosted profiles are read only here."
      : !profile.model
        ? "Set the local model ID."
        : !profile.available && !directWorker()
          ? "Install Pi or select the direct worker."
          : report.generation !== profile.generation
            ? "Build the index for your current settings."
            : !report.queues.every((q) => q.prepared)
              ? "Prepare all six queues."
              : null;
  $("run").disabled = running || saving || dirty || !!reason;
  if (dirty)
    set("ready", "Save or revert your changes before starting. ", link("Go to setup →", "#setup"));
  else if (reason) set("ready", reason + " ", link("Go to setup →", "#setup"));
  else
    set(
      "ready",
      workerName() + " will send selected source to " + profile.model + " on port " + profile.port + ".",
    );
  if (!running)
    $("run").textContent =
      status === "paused" ? "Review resume settings" : "Review launch settings";
  else $("run").textContent = "Processing…";
}
function configView() {
  const c = profile;
  if (!c) {
    set(
      "runtime",
      para("Host configuration and processing controls are available only on the review computer."),
    );
    return;
  }
  $("demo").hidden = !c.demo;
  $("prepare-box").hidden = false;
  for (const k of ["schedule", "profile-box", "advanced", "selfcheck", "studies"])
    $(k).hidden = false;
  $("model").value = c.model;
  if ($("port").valueAsNumber !== c.port) set("local-models");
  $("port").value = c.port;
  $("context-window").value = c.contextWindow ?? "";
  $("contracts").checked = c.contracts;
  if (!$("local-worker").dataset.initialized) {
    $("local-worker").dataset.initialized = "1";
    if (c.preferDirect || !c.available) $("local-worker").value = "direct";
    try {
      const saved = sessionStorage.getItem("trace-local-worker:" + c.inventory);
      if (["pi", "direct"].includes(saved)) $("local-worker").value = saved;
    } catch {}
  }
  for (const name of ["model", "port", "context-window", "contracts", "local-worker", "list-models"])
    $(name).disabled = c.provider !== "local";
  set(
    "paths",
    kv("Inventory", c.inventory),
    kv("Repository root", c.root),
    kv("Approved", fmt(c.approvedFiles) + " files in " + fmt(c.repositories) + " repositories"),
  );
  set(
    "fact-status",
    c.factEvidence
      ? "Operator facts enabled · " + fmt(c.activeFileFacts) + " of " +
        fmt(c.operatorFacts) + " on active files. " +
        (c.activeFileFacts
          ? "Matching facts may reach blind reviews."
          : "Facts require an explicitly active file.")
      : "Operator facts off for campaigns and Findings Lab." +
        (c.operatorFacts ? " Targeted investigations can still include matching facts." : ""),
  );
  set(
    "runtime",
    chip(
      c.available ? "Pi dependencies detected" : "Pi unavailable · Direct works without Pi",
      c.available ? "good" : "",
    ),
    kv("System", c.platform + " · " + c.architecture),
    kv("Python", c.python),
    kv("Pi version", c.piVersion || "Missing"),
    kv("Node version", c.nodeVersion || "Missing"),
    ...Object.entries(c.dependencies).map(([key, path]) => kv(key + " path", path || "Missing")),
    para(
      c.platform === "macOS"
        ? "On Mac, Pi runs under your account in temporary folders with model tools disabled and no filesystem sandbox. Trace samples CPU and resident memory for each Pi process."
        : "On Linux, Pi runs under Bubblewrap. Check user namespace support if the self-test fails.",
    ),
    para(
      c.available
        ? "The offline test runs Pi against synthetic data and a temporary loopback fixture. It cannot verify the selected model."
        : (c.missing?.length ? "Missing " + c.missing.join(", ") + ". " : "") +
            "For streaming reviews, run ./install.sh --check, then ./install.sh and restart this dashboard.",
    ),
  );
  destination();
}
function destination() {
  set(
    "destination",
    profile.provider === "local"
      ? (directWorker() ? "Non-streaming requests without Pi or API keys" : "Streaming requests via Pi") +
          " to http://127.0.0.1:" +
          $("port").value +
          "/v1/chat/completions. The server must report token usage."
      : "This " +
          profile.provider +
          " inventory is read only. Prepare a new local inventory to switch providers.",
  );
}
async function listLocalModels() {
  if (!$("port").reportValidity()) return;
  const port = $("port").valueAsNumber;
  const currentPort = () => port === $("port").valueAsNumber && profile.provider === "local";
  $("list-models").disabled = true;
  set("local-models", "Checking port " + port + "…");
  try {
    const { models } = await api("control/local-models", { port });
    if (!currentPort()) return;
    set(
      "local-models",
      models.length ? "Select a served model ID" : "No models loaded on port " + port + ".",
      ...models.map((id) => button(id, () => {
        if (!currentPort()) return;
        $("model").value = id;
        $("model").dispatchEvent(new Event("input", { bubbles: true }));
        set("local-models", "Selected from port " + port + ". Check the context window before saving.");
      }, "queue-link")),
    );
  } catch (e) {
    if (currentPort()) set("local-models", e.message);
  } finally {
    $("list-models").disabled = profile.provider !== "local";
  }
}
function limits() {
  return Object.fromEntries([...new FormData($("limits"))].map(([k, v]) => [k, Number(v)]));
}
function capacity() {
  const f = limits();
  set(
    "capacity",
    "Up to " +
      Math.min(f.count, f.workers, Math.floor(f.tokens / 64000)) +
      " concurrent calls within these limits.",
  );
}
function row(item, generation) {
  item.generation = generation;
  const f = item.findings[0];
  const title = f?.title || item.path.split("/").pop();
  const v = button("", () => inspect(item), "record");
  v.append(
    chip(
      f?.priority || item.state,
      item.state === "bug" ? "attention" : item.state === "clean" ? "good" : "",
    ),
    box(
      "",
      node("span", title, "name"),
      node(
        "span",
        queueName(item) +
          " · " +
          item.path +
          " · L" +
          item.first +
          "–" +
          item.last +
          (item.findings.length > 1 ? " · " + item.findings.length + " claims" : "") +
          (item.attempts.length ? " · " + modelName(item.attempts.at(-1)) : "") +
          decisionSummary(item),
        "subtle",
      ),
    ),
    node("span", "→"),
  );
  return v;
}
function source(path, line, gen, label = "Region start") {
  const caption = "Show source · " + label + " L" + line;
  const area = box("");
  const b = button(caption, async () => {
    if (area.querySelector("pre")) {
      area.querySelector("pre").remove();
      b.textContent = caption;
      return;
    }
    // The rest of the page is inert while the evidence dialog is open.
    area.querySelector('[role="alert"]')?.remove();
    b.disabled = true;
    let data;
    try {
      data = await api(
        "excerpt?" +
          new URLSearchParams({
            generation: gen,
            path,
            line,
            ...(gen !== report.generation ? { archive: "1" } : {}),
          }),
      );
    } catch (error) {
      const warning = box("notice warn", error.message);
      warning.setAttribute("role", "alert");
      area.append(warning);
      return;
    } finally {
      b.disabled = false;
    }
    const pre = node("pre");
    data.lines.forEach((text, i) => {
      const value = String(data.first + i).padStart(5) + "   " + text + "\n";
      pre.append(data.first + i === line ? node("mark", value) : value);
    });
    area.append(pre);
    b.textContent = "Hide source";
  });
  area.append(b);
  return area;
}
function inspect(item) {
  const gen = item.generation;
  const parts = [
    para(queueName(item) + " · assignment " + item.job + " · " + item.state),
    node("code", item.path + " @ " + item.revision.slice(0, 12)),
    para(item.summary || "No summary returned."),
    source(item.path, item.first, gen),
  ];
  if (!report.example && item.scope === "source")
    parts.push(
      button("Open source explorer →", () => {
        $("dialog").close();
        explorer.open(gen, item.pass, item.path, item.job);
      }),
    );
  if (item.edge) {
    const [path, line] = item.edge.slice(-3);
    parts.push(
      node("h3", "Proposed connection"),
      node("code", path + " @ " + item.partnerRevision.slice(0, 12)),
      source(path, line, gen, "Partner"),
    );
  }
  for (const [i, f] of item.findings.entries()) {
    parts.push(node("h3", (f.priority || "Candidate") + " · " + f.title));
    for (const field of ["trigger", "expected", "actual", "impact", "test"])
      if (f[field]) parts.push(node("b", cap(field)), para(f[field]));
    if (f.line) parts.push(source(item.path, f.line, gen, "Cited line"));
    for (const attempt of item.checks) {
      const review = attempt.checks[i];
      if (review)
        parts.push(para(
          (attempt.focus
            ? "Local spot check · " + fmt(attempt.focus.bytes) + " bytes · " + fmt(attempt.focus.lines) + " lines · "
            : "Reviewer check · ") + modelName(attempt) + " · " + review.verdict + " · " + review.reason,
        ));
    }
    if (!report.example) parts.push(decisionEditor(item, i));
  }
  if (
    !report.example &&
    item.scope === "source" &&
    ["clean", "bug", "uncertain"].includes(item.state)
  ) {
    const details = node("details");
    details.append(
      node("summary", "Independent packet label · " + (item.control?.status || "unlabeled")),
      para(
        "Use a test or independent inspection. This label scores the same prompt and file across models, without changing claims or coverage.",
      ),
      decisionEditor(item, null),
    );
    parts.push(details);
  }
  if (item.attempts.length) {
    const headings = ["Attempt", "Verdict", "Tokens", "Seconds", "Est. USD", "Context"];
    const rows = [
      ...item.attempts.map((x) => ["Review", x]),
      ...item.checks.map((x) => [x.focus ? "Spot check" : "Check", x]),
    ];
    const pair = (label, sub) => box("", node("div", label), node("div", sub, "subtle"));
    const attempts = table(
      headings,
      rows.map(([stage, a]) => [
        pair(stage + " " + a.attempt, modelName(a)),
        a.status === a.verdict ? a.verdict : pair(a.verdict, a.status),
        a.outputTokens == null ? (a.metered ? fmt(a.tokens) : "Unmetered") : pair(fmt(a.tokens), fmt(a.outputTokens) + " output"),
        fmt(a.seconds),
        money(a.estimatedUsd),
        a.contextLimitHits == null && a.compactions == null ? "—" :
          pair(fmt(a.contextLimitHits) + " limit hits", fmt(a.compactions) + " compactions"),
      ]),
    );
    attempts.classList.add("attempts");
    for (const cell of attempts.querySelectorAll("td:not(:first-child)"))
      cell.dataset.label = headings[cell.cellIndex];
    parts.push(node("h3", "Review attempts"), attempts);
  }
  for (const a of [...item.attempts, ...item.checks]) {
    if (a.contextLimitHits || a.compactions || a.status === "length") {
      parts.push(
        para(
          modelName(a) +
            " · " +
            fmt(a.contextWindow) +
            " token window · peak turn " +
            fmt(a.peakTurnTokens) +
            " tokens · " +
            fmt(a.compactionFailures) +
            " compaction failures." +
            (a.compactPacket
              ? a.rejectedRequests
                ? " Retried once with shorter system instructions."
                : " Shortened system instructions before sending."
              : "") +
            (a.status === "context_limit"
              ? " Context exhausted. Try a larger window or smaller assignment."
              : "") +
            (a.status === "length" ? " Output truncated. Check the output limit." : ""),
        ),
      );
    }
  }
  parts.push(
    para(
      "Source is limited to eight surrounding lines on each side and 1,200 characters per line.",
    ),
    button("Export record", () => download(item, "assignment-" + item.job)),
  );
  modal("Assignment details", ...parts);
}
async function records(reset = true) {
  if (!report) return;
  if (reset) {
    pageStack = [];
    offset = 0;
  }
  const id = ++pageId;
  const reviewer = $("result-by").selectedOptions[0];
  const params = {
    kind: $("kind").value,
    plan: $("queue").value,
    after: offset,
    search: $("result-search").value,
    by: reviewer?.dataset.worker || $("result-by").value,
    ...(reviewer?.dataset.checker
      ? { checker: reviewer.dataset.checker, effort: reviewer.dataset.effort }
      : {}),
    generation: $("result-gen").value || report.generation || "",
  };
  // Never display or export rows from a previous filter while a new request
  // is pending. Ignore late failures as well as late successes.
  latestPage = null;
  $("page-export").disabled = $("previous").disabled = $("more").disabled = true;
  set("records", empty("Loading records…"));
  let data;
  try {
    data = await api("records?" + new URLSearchParams(params));
  } catch (error) {
    if (id !== pageId) return;
    set("records", empty("Records unavailable. Choose Refresh to retry."));
    throw error;
  }
  if (id !== pageId) return;
  latestPage = data;
  $("page-export").disabled = false;
  $("previous").disabled = !pageStack.length;
  $("more").disabled = data.next === null;
  set(
    "records",
    ...(data.items.length
      ? data.items.map((item) => row(item, data.generation))
      : [empty("No matching records in the selected queues.")]),
  );
}
function repos() {
  const filter = $("filter").value.toLowerCase();
  const list = inventory.filter((r) => r.name.toLowerCase().includes(filter));
  set(
    "repos",
    list.length
      ? table(
          ["Repository", "Revision", "Status", "Files", "Excluded"],
          list.map((r) => [
            r.name,
            node("code", r.revision.slice(0, 12)),
            r.active === true ? "Included" : r.active === false ? "Retired" : "Unknown",
            fmt(r.files),
            fmt(r.excluded),
          ]),
        )
      : empty("No matching repositories."),
  );
}
async function loadView() {
  if (current === "guide") return report.example ? switchView() : appGuide.load();
  if (current === "leads") return report.example ? switchView() : leadLab.load();
  if (current === "source") {
    if (report.example) return switchView();
    return explorer.load();
  }
  if (current === "results") return records();
  if (current === "inventory") {
    inventory = (await api("inventory")).items;
    repos();
  } else if (current === "overview" || current === "activity") {
    const home = current === "overview";
    const params = { kind: home ? "findings" : "activity", generation: report.generation || "" };
    const response = await api("records?" + new URLSearchParams(params));
    if (response.generation !== report.generation) return;
    set(
      home ? "sample" : "recorded",
      ...(response.items.length
        ? response.items.slice(0, home ? 4 : 6).map((item) => row(item, response.generation))
        : [empty(home ? "No candidate findings recorded." : "No attempts recorded yet.")]),
    );
  }
}
function sync() {
  $("sync").className = "";
  set("sync", report.example ? "Study snapshot" : "Updated " + new Date().toLocaleTimeString());
}
async function refresh(full = false) {
  if (loading) return;
  loading = true;
  try {
    const previous = report?.generation,
      old = report?.totals;
    // Publish the initial state together. A transient failure on any of these
    // routes must retry the complete bootstrap before enabling controls.
    const next = await api("summary");
    if (!next.example && full) {
      const settings = await api("settings");
      const pulse = await api("pulse");
      profile = settings;
      job = pulse.job;
    }
    report = next;
    $("example").hidden = !report.example;
    if (full && !report.example) configView();
    if (previous !== report.generation) {
      $("use-docs").checked = false;
      $("collect-docs").checked = true;
      for (const input of $("limits").querySelectorAll("input")) input.value = input.defaultValue;
      try {
        const saved = JSON.parse(localStorage.getItem("trace-limits-" + report.generation));
        if (saved)
          for (const input of $("limits").querySelectorAll("input"))
            if (Number.isInteger(saved[input.name])) input.value = saved[input.name];
      } catch {}
      capacity();
    }
    stats();
    renderJob();
    sync();
    if (
      full ||
      previous !== report.generation ||
      (current === "leads" && job?.action === "leads") ||
      (current !== "results" &&
        ["attempts", "tokens", "unmetered", "answered", "candidates"].some(
          (field) => old?.[field] !== report.totals[field],
        ))
    )
      await loadView();
  } finally {
    loading = false;
  }
}
let lastSync = 0;
async function poll() {
  try {
    if (!document.hidden && !loading && !saving && !report) {
      await refresh(true);
      $("error").hidden = true;
      lastSync = Date.now();
    } else if (!document.hidden && !loading && !saving && report && !report.example) {
      const prior = job;
      const pulse = await api("pulse");
      if (job !== prior || saving || loading) return;
      job = pulse.job;
      renderJob();
      if (prior?.id !== job?.id || prior?.state !== job?.state || Date.now() - lastSync > 12000) {
        await refresh();
        lastSync = Date.now();
      }
    }
  } catch (e) {
    lastSync = 0;
    $("sync").className = "stale";
    set("sync", "Disconnected · retrying");
  } finally {
    setTimeout(poll, 2000);
  }
}
async function control(action, body) {
  saving = true;
  renderJob();
  try {
    job = await api("control/" + action, body);
    if (action === "run") {
      try {
        localStorage.setItem("trace-limits-" + body.generation, JSON.stringify(job.settings));
      } catch {}
    }
    $("error").hidden = true;
  } finally {
    saving = false;
    renderJob();
  }
  location.hash = "activity";
}
function init() {
  initScores();
  leadLab.init();
  appGuide.init();
  document.querySelectorAll("nav a").forEach((a) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"),
      path = document.createElementNS(svg.namespaceURI, "path");
    for (const [k, v] of Object.entries({
      width: 18,
      height: 18,
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      "stroke-width": 1.8,
      "stroke-linejoin": "round",
      "stroke-linecap": "round",
      "aria-hidden": "true",
    }))
      svg.setAttribute(k, v);
    path.setAttribute("d", a.dataset.icon);
    svg.append(path);
    a.prepend(svg);
  });
  window.onhashchange = switchView;
  $("reload").onclick = wrap(async () => {
    $("error").hidden = true;
    await refresh(true);
  });
  $("export").onclick = () => {
    if (report) {
      const { sharing, ...workspace } = report;
      download(workspace, "summary");
    }
  };
  $("page-export").onclick = () => {
    if (latestPage) download(latestPage, "records");
  };
  $("queue").onchange = $("kind").onchange = $("result-by").onchange = wrap(() => records());
  let searchTimer;
  $("result-search").oninput = () => {
    clearTimeout(searchTimer);
    pageId++;
    $("page-export").disabled = true;
    searchTimer = setTimeout(
      wrap(() => records()),
      180,
    );
  };
  $("manage").onclick = () => {
    if ($("manage").hash === "#results") selectResults(report.generation, "findings");
  };
  $("result-gen").onchange = wrap(() => {
    populateQueues();
    return records();
  });
  explorer.init();
  $("show-findings").onclick = () => {
    selectResults(report.generation, "findings");
  };
  $("ledger").onclick = () => {
    selectResults(report.generation, "activity");
  };
  $("previous").onclick = wrap(() => {
    offset = pageStack.pop() || 0;
    return records(false);
  });
  $("more").onclick = wrap(() => {
    pageStack.push(offset);
    offset = latestPage.next;
    return records(false);
  });
  $("filter").oninput = repos;
  $("list-models").onclick = wrap(listLocalModels);
  $("profile").oninput = (event) => {
    if (event.target === $("port")) set("local-models");
    if (event.target === $("local-worker")) {
      try {
        sessionStorage.setItem("trace-local-worker:" + profile.inventory, $("local-worker").value);
      } catch {}
    }
    destination();
    renderJob();
    set("saved", "");
  };
  $("scope-list").onclick = wrap(async () => {
    const data = await api("scope");
    fileList(
      "Approved files",
      data.deployment || "Review the pinned revisions before indexing.",
      data.repositories.flatMap((r) =>
        r.paths.map((path) => [r.name + "/" + path, r.revision.slice(0, 12)]),
      ),
    );
  });
  $("coverage-files").onclick = wrap(async () => {
    const data = await api(
      "coverage-files?" + new URLSearchParams({ generation: report.generation }),
    );
    if (data.generation !== report.generation) throw Error("Inventory changed. Refresh coverage.");
    fileList(
      "Excluded files and parse failures",
      "Inventory " +
        data.generation.slice(0, 12) +
        ". Excluded paths have no assignments. Files with parse failures can still have source reviews, but structural links may be missing.",
      [
        ...data.parseFailures.map((path) => [path, "Parse failure"]),
        ...data.excluded.map((path) => [path, "Excluded"]),
      ],
      button("Export all paths in this list", () => download(data, "coverage-files")),
    );
  });
  $("limits").oninput = capacity;
  capacity();
  document
    .querySelectorAll("[data-action]")
    .forEach(
      (b) => (b.onclick = wrap(() => control(b.dataset.action, { generation: report.generation }))),
    );
  $("pause").onclick = wrap(() => control("pause", { id: job.id }));
  $("limits").onsubmit = wrap((e) => {
    e.preventDefault();
    const f = limits();
    if (f.recover_output && f.recover_output < f.output_tokens)
      throw Error("Retry output must cover the first output allowance.");
    const body = {
      ...f,
      generation: report.generation,
      live: true,
      direct_worker: directWorker(),
      collect_docs: $("collect-docs").checked,
      use_docs: $("use-docs").checked,
    };
    modal(
      "Start local review?",
      para(
        "Trace will send selected source and context to your configured loopback endpoint. Check its routing before continuing.",
      ),
      kv("Worker", workerName()),
      kv("Model", profile.model),
      kv("Endpoint", "127.0.0.1:" + profile.port),
      kv("Assignments", fmt(f.count)),
      kv("Workers", fmt(f.workers)),
      kv("Token budget", fmt(f.tokens)),
      kv("Time limit", fmt(f.seconds) + " s"),
      kv("Consecutive failures", f.max_failures || "Off"),
      kv("Starts per minute", f.starts_per_minute || "Unlimited"),
      kv("Output per call", fmt(f.output_tokens)),
      kv("Retry output", f.recover_output || "Off"),
      kv(
        "Draft behavior notes",
        body.collect_docs && Math.max(f.output_tokens, f.recover_output) >= 1024
          ? "General source reviews with at least 1,024 output tokens"
          : "Off",
      ),
      kv("Send approved notes", body.use_docs ? "Connected source reviews" : "Off"),
      para(
        "Pausing stops further assignments after admitted work. Usage already sent to the model counts.",
      ),
      button(
        "Start local review",
        () => {
          $("dialog").close();
          return control("run", body);
        },
        "primary",
      ),
    );
  });
  $("profile").onsubmit = wrap(async (e) => {
    e.preventDefault();
    saving = true;
    renderJob();
    try {
      profile = await api("control/profile", {
        fingerprint: profile.fingerprint,
        model: $("model").value.trim(),
        port: Number($("port").value),
        contextWindow: $("context-window").valueAsNumber || null,
        contracts: $("contracts").checked,
      });
      configView();
      stats();
      set(
        "saved",
        "Settings saved. " +
          (profile.generation === report.generation
            ? "The current inventory matches."
            : "Build the index to use this configuration."),
      );
    } finally {
      saving = false;
      renderJob();
    }
  });
  $("selfcheck").onclick = wrap(async () => {
    saving = true;
    renderJob();
    set("check", "Testing Pi with a local example…");
    try {
      set("check", (await api("control/selfcheck", {})).message);
    } catch (e) {
      set("check", e.message);
    } finally {
      saving = false;
      renderJob();
    }
  });
  switchView();
  refresh(true)
    .catch(showError)
    .finally(() => {
      lastSync = Date.now();
      poll();
    });
}
init();
