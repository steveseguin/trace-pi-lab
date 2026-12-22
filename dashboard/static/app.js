"use strict";
const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const esc = (s) =>
  String(s).replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const icon = (name) => '<svg aria-hidden="true"><use href="/static/icons.svg#' + name + '"/></svg>';
const num = (n) => Number(n).toLocaleString("en-US");
const quantity = (n, unit, plural = unit + "s") => num(n) + " " + (n === 1 ? unit : plural);
const file = (p) => p.split("/").at(-1);
const size = (f) => f.end - f.start + 1;
const display = (f) => esc(f.name) + "()";
const time = (t) =>
  new Date(t * 1000).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const showModel = (m) => {
  if (m === "nvidia/nemotron-3.5-lightning-30b-a3b") return "Nemotron 3.5 Lightning";
  return m === "z-ai/glm-5.3-flash" ? "GLM-5.3-Flash" : m;
};
const btn = (action, label, cls = "", extra = "") =>
  '<button data-do="' + action + '" class="' + cls + '" ' + extra + ">" + label + "</button>";
const palette = ["#35465d", "#536fa5", "#7499ec", "#63cbe1", "#5ee5ba"];
const sizeLabels = ["1–5", "6–10", "11–25", "26–50", "51+"];
const areas = {
  Booking: "#5de3bf",
  Orders: "#7e9dfb",
  Travel: "#55cbe4",
  Services: "#f1bb76",
  Platform: "#b092ed",
  Interfaces: "#6984ac",
};
const stateColors = {
  unreviewed: "#303a4b",
  queued: "#e9bd73",
  running: "#8aa6ff",
  done: "#54d9b7",
  issue: "#fd8487",
  failed: "#a68dc3",
};
const stateNames = {
  unreviewed: "Unreviewed",
  queued: "Queued",
  running: "Reviewing",
  done: "Reviewed",
  issue: "Findings",
  failed: "Failed",
  cancelled: "Cancelled",
  interrupted: "Interrupted",
};
const targetColor = (f) => palette[[5, 10, 25, 50, Infinity].findIndex((t) => size(f) <= t)];
const flag = (state) =>
  '<span data-status="' +
  state +
  '" class="flag status ' +
  (state === "issue" ? "flagged" : state) +
  '">' +
  stateNames[state] +
  "</span>";
const badge = (level) =>
  '<span data-priority="' +
  level +
  '" class="badge" style="--tone:var(--' +
  level.toLowerCase() +
  ')">' +
  level +
  "</span>";
const empty = (ico, title, text, button = "") =>
  '<div class="empty">' + icon(ico) + "<h3>" + title + "</h3><p>" + text + "</p>" + button + "</div>";
const dlg = $("#dialog");
let D,
  F,
  model,
  selected,
  ctx,
  relation = "callers",
  mode = "size",
  col,
  tab,
  filter = "All",
  jobFilter = "all",
  limit = 8,
  areaByCluster;
let state = { jobs: [], version: -1, models: [] },
  lastById = {},
  flagged = new Set(),
  openReview,
  reviewRequest = 0,
  selectionRequest = 0,
  pendingSelection,
  completed,
  issues,
  gridCells,
  toastTimer,
  queryId = 0;
function toast(msg) {
  $("#toast").textContent = msg;
  $("#toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("#toast").hidden = true), 4000);
}
let reloadingIndex = false;
async function api(path, body) {
  const headers = D ? { "X-Snapshot": D.digest } : {};
  if (D?.inputDigest) headers["X-Review-Inputs"] = D.inputDigest;
  const options = { headers };
  if (body !== undefined) {
    options.method = "POST";
    headers["Content-Type"] = "application/json";
    headers["X-Review-UI"] = "1";
    options.body = JSON.stringify(body);
  }
  const res = await fetch("/api/" + path, options);
  const data = await res.json().catch(() => null);
  if (data?.code === "index_changed" || (D && data?.digest && data.digest !== D.digest)) {
    if (!reloadingIndex) {
      reloadingIndex = true;
      dlg.close();
      $("main").hidden = true;
      $("#loading").textContent = "The code changed. Reloading the map…";
      $("#loading").hidden = false;
      location.reload();
    }
  }
  if (reloadingIndex) throw Error("The code changed. Reloading the map…");
  if (!res.ok || !data) throw Error(data?.error || "Request failed. Refresh the page.");
  return data;
}
function modal(title, html, wide = false) {
  reviewRequest++;
  openReview = null;
  selectionRequest++;
  pendingSelection = null;
  $("#modal").innerHTML =
    '<div class="row title"><h2>' +
    title +
    "</h2>" +
    btn("close", icon("x"), "quiet icon", 'aria-label="Close"') +
    '</div><div class="modal-content stack">' +
    html +
    "</div>";
  $("#dialog").className = wide ? "wide" : "";
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
}
function openPage() {
  tab = ["reviews", "findings"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "map";
  for (const el of $$("[data-tab]")) {
    el.classList.toggle("active", el.dataset.tab === tab);
    $("#" + el.dataset.tab).hidden = el.dataset.tab !== tab;
  }
  if (tab === "map") resizeMap();
  if (tab === "reviews") reviews();
  if (tab === "findings") findings();
  window.scrollTo(0, 0);
}
function go(page) {
  dlg.close();
  if (tab !== page) location.hash = page;
  else openPage();
}
const pending = () => state.jobs.filter((j) => ["queued", "running"].includes(j.state));
const sense = (i) => (flagged.has(i) ? "issue" : lastById[i]?.state);
const findingsFor = (job) => job.findings.map((f, i) => ({ ...f, job, key: job.id + "-" + i }));
const activityLabel = (event) =>
  event.action + " · " + (event.action === "read" ? file(event.label) : event.label);
function renderStatus() {
  const current = state.jobs.filter((j) => !j.previousInputs);
  const finished = current.filter((j) => j.state === "done");
  completed = new Set(finished.map((j) => j.fid));
  issues = finished.flatMap(findingsFor).sort((a, b) => a.priority.localeCompare(b.priority));
  flagged = new Set(issues.map((f) => f.job.fid));
  lastById = {};
  for (const j of current) if (j.state !== "cancelled" && !lastById[j.fid]) lastById[j.fid] = j;
  const queued = pending().length;
  $("#pending").textContent = queued;
  $("#pending").hidden = !queued;
  $("#total").textContent = issues.length;
  const progress = (100 * completed.size) / F.length;
  $("#progress").innerHTML =
    "<span>" +
    num(completed.size) +
    " / " +
    num(F.length) +
    ' reviewed</span><div class="track"><i style="width:' +
    progress +
    '%"></i></div><strong>' +
    Number(progress.toFixed(2)) +
    "%</strong>" +
    btn(
      "reviews",
      icon(state.active ? "activity" : "list") +
        (state.active ? "Reviewing" : queued + " in queue") +
        icon("chevron-right"),
      "quiet",
    );
  $("#new").innerHTML =
    icon(state.ready && !state.active ? "play" : "list-plus") +
    (state.active || !state.ready ? "Queue review" : "Start review");
  paint();
  directory();
  if (selected != null) targetStatus();
  if (tab === "reviews") reviews();
  if (tab === "findings") findings();
}
async function refresh(force = false) {
  const n = ++queryId;
  const r = await api("status?version=" + (force ? -1 : state.version));
  if (queryId !== n) return;
  const readyChanged = state.ready !== r.ready;
  const modelsChanged = JSON.stringify(state.models) !== JSON.stringify(r.models);
  Object.assign(state, r);
  if (modelsChanged || !model) {
    const before = model;
    if (!state.models.includes(model)) setModel(preferredModel());
    if (before !== model && dlg.open && $("#count")) {
      dlg.close();
      toast("The model list changed. Reopen New review to check the model.");
    }
  }
  if (dlg.open && $("#selectModel") && (modelsChanged || readyChanged)) settings();
  $("#connection").classList.toggle("ready", state.ready);
  state.disconnected = false;
  if (r.jobs || readyChanged || modelsChanged) renderStatus();
  if (dlg.open && openReview && ["queued", "running"].includes(openReview.state)) {
    const latest = state.jobs.find((j) => j.id === openReview.id);
    if (latest && latest.state !== openReview.state) await job(latest.id, true);
  }
}
function resizeMap() {
  if (!D || tab !== "map") return;
  const w = $("#grid").clientWidth;
  if (!w) return;
  const next =
    w < 415
      ? 44
      : w < 530
        ? 49
        : w < 610
          ? 53
          : w < 740
            ? 58
            : w < 840
              ? 62
              : w < 970
                ? 68
                : w < 1120
                  ? 72
                  : 82;
  if (col === next) return;
  col = next;
  const grid = $("#grid");
  grid.style.setProperty("--cols", col);
  grid.style.setProperty("--gap", w < 460 ? "2px" : "3px");
  grid.innerHTML =
    F.map((f) => '<div class="cell" data-fid="' + f.id + '"></div>').join("") +
    '<div class="cell pad"></div>'.repeat((col - (F.length % col)) % col);
  gridCells = $$("[data-fid]");
  paint();
}
function paint() {
  if (!gridCells) return;
  const active = state.jobs.find((j) => j.state === "running");
  const opened = new Set(active?.opened);
  $("#live").hidden = !active;
  if (active) {
    const count = new Set([...opened].map((p) => p.split("/")[0])).size;
    const step = active.activity.at(-1);
    const note = step ? activityLabel(step) : "Starting Pi…";
    $("#live").innerHTML = btn(
      "job",
      icon("activity") +
        "<span>Pi · " +
        display(F[active.fid]) +
        " · " +
        esc(note) +
        "</span><small>" +
        quantity(opened.size, "file") +
        " · " +
        quantity(count, "cluster") +
        "</small>" +
        icon("chevron-right"),
      "quiet",
      'data-id="' + active.id + '"',
    );
  }
  const labels =
    mode === "size"
      ? sizeLabels
      : mode === "area"
        ? Object.keys(areas)
        : Object.keys(stateColors).map((k) => stateNames[k]);
  const colors =
    mode === "size" ? palette : mode === "area" ? Object.values(areas) : Object.values(stateColors);
  $("#legend").innerHTML =
    (mode === "size"
      ? '<strong data-help="Each color shows how many lines of code are in one function.">Lines of code</strong>'
      : "") +
    labels
      .map(
        (name, i) =>
          '<span data-index="' +
          i +
          '"><b class="swatch" style="--tone:' +
          colors[i] +
          '"></b>' +
          name +
          "</span>",
      )
      .join("") +
    (active ? '<span><b class="swatch opened"></b>File opened by Pi</span>' : "") +
    "<span>1 block = 1 function</span>";
  gridCells.forEach((el, i) => {
    const j = lastById[i];
    const status = sense(i);
    const mark = status === "interrupted" ? "failed" : status || "unreviewed";
    el.classList.toggle("chosen", i === selected);
    el.classList.toggle("busy", j?.state === "running");
    el.classList.toggle("opened", opened.has(F[i].path));
    el.style.setProperty(
      "--tone",
      mode === "size"
        ? targetColor(F[i])
        : mode === "area"
          ? areas[areaByCluster[F[i].cluster]]
          : stateColors[mark],
    );
  });
}
function focusCluster(cluster) {
  if (!gridCells) return;
  gridCells.forEach((el, i) => el.classList.toggle("faint", !!cluster && F[i].cluster !== cluster));
}
function directory() {
  const sorted = D.clusters.slice().sort((a, b) => b.ids.length - a.ids.length);
  const active = selected == null ? null : sorted.find((c) => c.name === F[selected].cluster);
  if (active && sorted.indexOf(active) >= limit)
    sorted.unshift(...sorted.splice(sorted.indexOf(active), 1));
  $("#clusters").innerHTML =
    '<div class="tr headings"><span data-help="An app or service in this project.">Cluster</span><span class="num" data-help="How many files are in this part of the map.">Files</span><span class="num" data-help="How many blocks belong to this app or service.">Functions</span><span data-help="The share of functions the AI has finished checking in this app or service.">Reviewed</span><span></span></div>' +
    sorted
      .slice(0, limit)
      .map((c) => {
        const percent = Math.round((c.ids.filter((i) => completed.has(i)).length * 100) / c.ids.length);
        return btn(
          "cluster",
          '<span class="row">' +
            icon("box" + "es") +
            esc(c.name) +
            '</span><span class="num">' +
            c.files +
            '</span><span class="num">' +
            c.ids.length +
            '</span><span class="row"><span class="track"><i style="width:' +
            percent +
            '%"></i></span>' +
            percent +
            "%</span>" +
            icon("chevron-right"),
          "tr" + (active === c ? " chosen" : ""),
          'data-name="' + esc(c.name) + '"',
        );
      })
      .join("") +
    '<div style="display:flex;justify-content:center;border-top:1px solid var(--line)">' +
    btn(
      "more",
      limit === 8
        ? "Show all " + D.clusters.length + " clusters " + icon("chevron-down")
        : "Show fewer " + icon("chevron-up"),
      "quiet",
    ) +
    "</div>";
}
function targetStatus() {
  const runs = state.jobs.filter((j) => j.fid === selected);
  const status = flag(sense(selected) || "unreviewed");
  $("#targetState").innerHTML = !runs.length
    ? status
    : runs.length === 1 && !runs[0].previousInputs && runs[0].state !== "cancelled"
      ? btn("job", status, "quiet", 'data-id="' + runs[0].id + '"')
      : btn("history", status + '<span class="counter">' + runs.length + "</span>", "quiet");
}
function historyDialog() {
  const runs = state.jobs.filter((j) => j.fid === selected);
  modal(
    icon("history") + display(F[selected]),
    "<p>All reviews for this function, newest first. Choose a review to see its details.</p>" +
      runs
        .map((j) =>
          btn(
            "job",
            flag(j.state) +
              "<span><strong>" +
              esc(showModel(j.model)) +
              "</strong><small>#" +
              j.id +
              " · " +
              time(j.created) +
              (j.state === "done" ? " · " + quantity(j.findings.length, "finding") : "") +
              (j.previousInputs ? " · Previous version" : "") +
              "</small></span>" +
              icon("chevron-right"),
            "entry",
            'data-id="' + j.id + '"',
          ),
        )
        .join(""),
  );
}
function format(text, path, start = 1, from = 0, to = 0) {
  const lang =
    { java: "java", js: "javascript", go: "go", py: "python" }[path.split(".").at(-1)] || "javascript";
  // Balance highlighted spans around each line, including multiline comments.
  const stack = [];
  const lines = hljs
    .highlight(text, { language: lang, ignoreIllegals: true })
    .value.replace(/<span [^>]*>|<\/span>|\n/g, (part) => {
      if (part === "\n") return "</span>".repeat(stack.length) + "\n" + stack.join("");
      if (part === "</span>") stack.pop();
      else stack.push(part);
      return part;
    })
    .split("\n");
  return (
    "<pre>" +
    lines
      .map(
        (l, k) =>
          '<span data-line="' +
          (start + k) +
          '" class="line' +
          (start + k >= from && start + k <= to ? " mark" : "") +
          '">' +
          l +
          "</span>",
      )
      .join("") +
    "</pre>"
  );
}
async function choose(id, scroll = false) {
  const f = F[id];
  if (!f) return;
  if (document.body.classList.contains("expanded")) expand();
  dlg.close();
  const request = ++selectionRequest;
  pendingSelection = id;
  let res;
  try {
    res = await api("function/" + id);
  } catch (err) {
    if (request === selectionRequest) toast(err.message);
    return;
  } finally {
    if (request === selectionRequest) pendingSelection = null;
  }
  if (request !== selectionRequest) return;
  gridCells?.[selected]?.classList.remove("chosen");
  selected = id;
  gridCells?.[id]?.classList.add("chosen");
  $("#grid").setAttribute(
    "aria-label",
    "Selected " + f.name + " in " + f.cluster + ". Arrow keys to move, Enter for source.",
  );
  targetStatus();
  directory();
  ctx = res;
  const lines = ctx.source.split("\n");
  const indent = lines.reduce((n, line) => (line.trim() ? Math.min(n, line.search(/\S/)) : n), Infinity);
  const excerpt = lines
    .slice(0, 10)
    .map((l) => l.slice(indent))
    .join("\n");
  $("#inspect").innerHTML =
    '<div class="row fun">' +
    icon("square-function") +
    "<span>" +
    display(f) +
    "</span></div>" +
    '<div class="path" data-help="The app or service that contains this function.">' +
    icon("boxes") +
    esc(f.cluster) +
    '</div><div class="path" data-help="The line numbers show where this function starts and ends in ' +
    esc(f.path) +
    '">' +
    icon("file-code-2") +
    esc(file(f.path)) +
    '<span class="ln">L' +
    f.start +
    "–" +
    f.end +
    "</span></div>" +
    '<div class="source">' +
    format(excerpt, f.path, f.start) +
    '</div><div class="preview-end row push"><span>' +
    quantity(size(f), "line") +
    "</span>" +
    btn("source", "View source " + icon("arrow-up-right"), "link") +
    "</div>";
  relation = ["callers", "calls", "similar"].find((r) => ctx[r].length) || "callers";
  connections();
  if (scroll && innerWidth <= 800) $("#target").scrollIntoView({ behavior: "smooth", block: "start" });
}
function entry(id, subtitle, ico) {
  const g = F[id];
  return btn(
    "select",
    icon(ico) +
      "<span><strong>" +
      display(g) +
      "</strong><small>" +
      esc(subtitle) +
      "</small></span>" +
      icon("chevron-right"),
    "entry",
    'data-id="' + id + '"',
  );
}
const relations = {
  callers: ["Callers", "arrow-down-right"],
  calls: ["Calls", "arrow-up-right"],
  similar: ["Similar", "copy"],
};
function connections() {
  $("#related").hidden = false;
  $("#related").innerHTML =
    '<div class="row title"><h2>' +
    icon("network") +
    "Connections</h2>" +
    btn("explain", icon("info"), "quiet icon", 'aria-label="How connections work"') +
    '</div><div class="tabs">' +
    Object.entries(relations)
      .map(([r, [label]]) =>
        btn(
          "relation",
          label + ' <span class="counter">' + ctx[r].length + "</span>",
          relation === r ? "active" : "",
          'data-type="' + r + '"',
        ),
      )
      .join("") +
    '</div><div class="links">' +
    (ctx[relation]
      .map((ref) => entry(ref.id, F[ref.id].cluster + " · " + ref.reason, relations[relation][1]))
      .join("") || empty("search", "No matches", "No indexed links of this kind.")) +
    "</div>";
}
function expand() {
  const big = document.body.classList.toggle("expanded");
  $("#expand").innerHTML = icon(big ? "minimize-2" : "maximize-2");
  $("#expand").setAttribute("aria-label", big ? "Restore map" : "Expand map");
  resizeMap();
}
async function source(path, from, to) {
  const res = await api("source?path=" + encodeURIComponent(path));
  modal(
    icon("file-code-2") + esc(file(path)),
    '<p class="mono">' +
      esc(path) +
      '</p><div class="source">' +
      format(res.lines.join("\n"), path, 1, from, to) +
      "</div>",
    true,
  );
  const pre = $("dialog pre");
  pre.scrollTop = Math.max(0, pre.querySelector(".mark").offsetTop - 70);
}
function search(cluster) {
  const candidates = cluster ? F.filter((f) => f.cluster === cluster) : F;
  modal(
    icon(cluster ? "boxes" : "search") + esc(cluster || "Search code"),
    '<input id="query" autocomplete="off" placeholder="Filter by function, file or cluster" aria-label="Filter by function, file or cluster"><div id="match" class="note"></div><div class="results"></div>',
    true,
  );
  const field = $("#query");
  function match() {
    const terms = field.value.trim().toLowerCase().split(/\s+/);
    const hits = candidates.filter((f) =>
      terms.every((t) => (f.name + " " + f.path).toLowerCase().includes(t)),
    );
    $("#match").textContent =
      quantity(hits.length, "match", "matches") + (hits.length > 100 ? " · Showing the first 100" : "");
    $(".results").innerHTML = hits
      .slice(0, 100)
      .map((f) => entry(f.id, f.cluster + " · " + file(f.path) + ":" + f.start, "square-function"))
      .join("");
    $(".results").scrollTop = 0;
  }
  field.oninput = match;
  field.onkeydown = (e) => {
    if (e.key === "Enter") $(".results button")?.click();
  };
  match();
  field.focus();
}
const priorities = () =>
  '<div id="priorities">' +
  Object.entries(D.priorities)
    .map(([k, v]) => '<div class="row">' + badge(k) + "<p>" + esc(v) + "</p></div>")
    .join("") +
  "</div>";
const setup = (details = false) =>
  state.ready
    ? '<div class="block"><strong class="row"><b class="dot ready"></b>Key configured</strong><p>Pi found a key on the host. Use Test connection to check that the model responds.</p></div>'
    : '<div class="block warning"><strong class="row"><b class="dot"></b>Waiting for NVIDIA setup</strong><p>' +
      (details
        ? "On the computer running Trace, open <code>~/.config/nvidia/agent.env</code> in your editor and save your new key as <code>NVIDIA_API_KEY</code>. Then click Check setup."
        : "You can save reviews now. Once NVIDIA is set up, go to Reviews and choose Start queue.") +
      "</p></div>";
function settings() {
  const available = state.models.length > 0;
  modal(
    icon("cpu") + "Pi settings",
    '<label>Hosted model<select id="selectModel"' +
      (available ? ">" : ' disabled><option value="">No models available</option>') +
      state.models
        .map(
          (m) =>
            '<option value="' +
            esc(m) +
            '" ' +
            (m === model ? "selected" : "") +
            ">" +
            esc(showModel(m)) +
            (m === D.default ? " (default)" : "") +
            "</option>",
        )
        .join("") +
      "</select></label>" +
      "<p>Pi uses NVIDIA for inference. New reviews use this model. Configure additional NVIDIA models in <code>~/.pi/agent/models.json</code> on the host.</p>" +
      setup(true) +
      "<details><summary>How reviews work</summary><p>Pi reads production source from the checkout. It traces state, searches for similar code, then evaluates impact. It cannot edit code or see the benchmark answers. NVIDIA receives the source Pi uses. No training or inference runs here.</p></details>" +
      "<details><summary>Priority guide</summary>" +
      priorities() +
      "</details>" +
      (state.ready && available
        ? '<p id="probeStatus" role="status">Test connection uses the saved key for one short request to NVIDIA. No source code is sent.</p>'
        : "") +
      '<div class="row push">' +
      btn(
        state.ready && available ? "probe" : "recheck",
        icon("refresh-cw") + (state.ready && available ? "Test connection" : "Check setup"),
        "quiet",
      ) +
      btn("save", "Done", "primary") +
      "</div>",
  );
  const status = $("#probeStatus");
  if (status) {
    const initial = status.textContent;
    $("#selectModel").onchange = () => (status.textContent = initial);
  }
}
function reviewDialog() {
  if (!model) return settings();
  const f = F[selected];
  const already = pending().some((j) => j.fid === selected);
  const preview = f
    ? `<div class="block"><div class="mono">${display(f)}</div><p>${esc(f.cluster)} · L${f.start}</p></div>`
    : "";
  const selectedOption = f
    ? `<option value="0" ${already ? "disabled" : ""}>Selected function${already ? " · already queued" : ""}</option>`
    : "";
  modal(
    icon("scan-search") + "New review",
    preview +
      '<label>Assignment<select id="count">' +
      selectedOption +
      [1, 5, 10, 25]
        .map(
          (n) =>
            '<option value="' + n + '">' + n + " random function" + (n === 1 ? "" : "s") + "</option>",
        )
        .join("") +
      "</select></label>" +
      "<p>Random assignments pick a cluster first, then a function this model hasn’t reviewed. Pi traces the state across projects before judging impact.</p>" +
      '<p class="row">' +
      icon("cpu") +
      " NVIDIA · " +
      esc(showModel(model)) +
      "</p>" +
      (!state.ready
        ? setup()
        : "<p>Pi will send relevant source code to NVIDIA. " +
          (state.active
            ? "New targets join the running queue."
            : "Starting also runs previously queued targets.") +
          "</p>") +
      '<div class="row footer">' +
      btn("close", "Cancel", "quiet") +
      (state.ready && !state.active ? btn("enqueue", "Queue only", "", 'data-intent="hold"') : "") +
      btn(
        state.ready && !state.active ? "run" : "enqueue",
        state.ready && !state.active ? icon("play") + "Start review" : "Add to queue",
        "primary",
        'data-intent="' + (state.active ? "join" : state.ready ? "start" : "hold") + '"',
      ) +
      "</div>",
  );
}
async function enqueue(intent) {
  const count = Number($("#count").value);
  const request = count ? { count, model, intent } : { fid: selected, model, intent };
  await api("queue", request);
  dlg.close();
  jobFilter = "all";
  await refresh(true);
  go("reviews");
}
function reviews() {
  const present = state.jobs.some((j) => j.state === "running");
  const queued = state.jobs.filter((j) => j.state === "queued").length;
  const list = state.jobs.filter(
    (j) =>
      jobFilter === "all" ||
      (jobFilter === "pending" ? ["running", "queued"].includes(j.state) : j.state === "done"),
  );
  const action = state.active
    ? btn("pause", icon("pause") + "Pause after current")
    : queued
      ? btn(
          state.ready && model ? "start" : "settings",
          state.ready && model ? icon("play") + "Start queue" : icon("settings") + "Set up NVIDIA",
          "primary",
        )
      : "";
  const summary = state.active ? "Running" : present ? "Pausing" : queued ? "Waiting" : "Idle";
  const rows = [
    ...list.filter((j) => j.state === "running"),
    ...list.filter((j) => j.state === "queued").reverse(),
    ...list.filter((j) => !["running", "queued"].includes(j.state)),
  ];
  $("#reviews").innerHTML =
    '<article class="card"><div class="row panel-top push"><h2>' +
    icon("history") +
    "Reviews <small>" +
    summary +
    '</small></h2><div class="row">' +
    action +
    "</div></div>" +
    '<div class="row panel-top push"><div class="seg">' +
    Object.entries({ all: "All", pending: "Queue (" + pending().length + ")", done: "Completed" })
      .map(([k, v]) => btn("jobfilter", v, jobFilter === k ? "active" : "", 'data-type="' + k + '"'))
      .join("") +
    "</div>" +
    '<span class="note">' +
    (queued && !state.active && !state.ready
      ? "Waiting for NVIDIA key"
      : quantity(completed.size, "unique function") + " reviewed") +
    "</span></div>" +
    (rows
      .map((j) => {
        const f = F[j.fid],
          last = j.activity.at(-1);
        const info =
          j.error ||
          (j.state === "running"
            ? last
              ? activityLabel(last)
              : "Starting Pi…"
            : j.state === "done"
              ? j.findings.length
                ? quantity(j.findings.length, "finding")
                : "No issues found"
              : "");
        return (
          '<div class="job">' +
          flag(j.state) +
          '<div class="info">' +
          btn("select", display(f), "link mono", 'data-id="' + j.fid + '"') +
          '<div class="sub">' +
          esc(f.cluster) +
          " · " +
          esc(showModel(j.model)) +
          (j.previousInputs ? " · Previous version" : "") +
          "</div>" +
          (info ? '<span class="note">' + esc(info) + "</span>" : "") +
          "</div><time>" +
          time(j.created) +
          "</time>" +
          btn("job", "Details", "", 'data-id="' + j.id + '"') +
          (["running", "queued"].includes(j.state)
            ? btn("cancel", icon("x"), "quiet icon", 'aria-label="Cancel review" data-id="' + j.id + '"')
            : "") +
          "</div>"
        );
      })
      .join("") ||
      empty(
        "inbox",
        "No reviews here",
        "Choose a starting function or assign a random batch.",
        btn("new", icon("plus") + "New review", "", model ? "" : "disabled"),
      )) +
    "</article>";
}
function issueHtml(f) {
  return (
    '<div class="issue"><div class="row">' +
    badge(f.priority) +
    "<div><h3>" +
    esc(f.title) +
    '</h3><div class="sub">' +
    esc(F[f.job.fid].cluster) +
    " · " +
    display(F[f.job.fid]) +
    " · " +
    esc(showModel(f.job.model)) +
    "</div></div></div>" +
    "<p>" +
    esc(f.impact) +
    '</p><details data-issue="' +
    f.key +
    '"><summary>Evidence &amp; regression test</summary>' +
    "<p><b>Trigger</b> " +
    esc(f.trigger) +
    "</p><p><b>Behavior</b> " +
    esc(f.behavior) +
    "</p><p><b>Test</b> " +
    esc(f.test) +
    "</p>" +
    f.evidence
      .map((c) =>
        btn(
          "evidence",
          icon("file-code-2") + esc(c.path) + ":" + c.line,
          "link",
          'data-path="' + esc(c.path) + '" data-line="' + c.line + '"',
        ),
      )
      .join("") +
    "</details></div>"
  );
}
function findings() {
  const opened = $$("#findings details[open]").map((el) => el.dataset.issue);
  const hits = issues.filter((f) => filter === "All" || f.priority === filter);
  $("#findings").innerHTML =
    '<article class="card"><div class="row panel-top push"><h2>' +
    icon("bug") +
    "Findings <small>" +
    issues.length +
    "</small></h2>" +
    btn("guide", icon("info") + "Priority guide", "quiet") +
    "</div>" +
    '<div class="row panel-top"><div class="seg">' +
    ["All", "P1", "P2", "P3", "P4"]
      .map((k) =>
        btn(
          "filter",
          k + " " + issues.filter((f) => k === "All" || f.priority === k).length,
          k === filter ? "active" : "",
          'data-type="' + k + '"',
        ),
      )
      .join("") +
    "</div></div>" +
    (hits.map(issueHtml).join("") ||
      empty(
        "scan-search",
        filter === "All" ? "No findings yet" : "No " + filter + " findings",
        completed.size
          ? "Pi can finish a review without finding an issue."
          : "Reported issues will appear here after a completed review.",
        btn("reviews", "View reviews " + icon("arrow-right")),
      )) +
    "</article>";
  for (const el of $$("#findings details")) el.open = opened.includes(el.dataset.issue);
}
async function job(id, automatic = false) {
  const request = ++reviewRequest;
  const j = await api("job/" + id);
  if (request !== reviewRequest || (automatic && !dlg.open)) return;
  const f = F[j.fid];
  const output = j.summary
    ? '<div class="block"><p>' +
      esc(j.summary) +
      "</p></div>" +
      findingsFor(j).map(issueHtml).join("") +
      '<details><summary>State trace</summary><p class="trace">' +
      esc(j.trace) +
      "</p></details>"
    : "";
  const activity = j.activity
    .map(
      (v) =>
        '<div class="row"><span>' +
        time(v.at) +
        '</span><span data-help="' +
        esc(v.label) +
        '">' +
        esc(activityLabel(v)) +
        "</span></div>",
    )
    .join("");
  modal(
    icon("history") + "Review #" + id,
    '<div class="row push">' +
      flag(j.state) +
      '<span class="note">' +
      esc(showModel(j.model)) +
      "</span></div>" +
      entry(j.fid, f.cluster + " · " + file(f.path) + ":" + f.start, "square-function") +
      (!j.input_digest
        ? "<p>The original source version was not recorded.</p>"
        : j.input_digest !== D.inputDigest
          ? "<p>The code or configuration has changed since this review.</p>"
          : "") +
      (j.error ? "<p>" + esc(j.error) + "</p>" : "") +
      output +
      (activity ? '<div class="block activity">' + activity + "</div>" : "") +
      (j.state === "queued" && !state.ready ? setup() : "") +
      '<div class="row footer">' +
      (j.state === "running" ? btn("job", "Refresh activity", "", 'data-id="' + id + '"') : "") +
      (j.state === "done" ? btn("export", "Download report", "", 'data-id="' + id + '"') : "") +
      btn("close", "Close", "primary") +
      "</div>",
    true,
  );
  openReview = j;
}
async function download(id) {
  const j = await api("job/" + id);
  const data = { ...j, target: F[j.fid] };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  a.download = "trainticket-review-" + id + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
async function shuffle() {
  const { fid } = await api("random", { model, fid: selected });
  go("map");
  await choose(fid, true);
}
// Older builds saved the default in "model" even when the user changed nothing.
// Only remember an explicit choice that differs from the host's current default.
const modelOverrideKey = "trace.modelOverride";
function preferredModel() {
  try {
    const saved = localStorage.getItem(modelOverrideKey);
    if (state.models.includes(saved)) return saved;
  } catch {
    // Private browsing may block storage.
  }
  return state.models.includes(D.default) ? D.default : state.models[0] || null;
}
function setModel(m) {
  model = m;
  $("#model").textContent = m ? showModel(m) : "No models available";
  $("#new").disabled = $("#shuffle").disabled = !m;
}
async function action(button) {
  const { do: act, id, type, name, mode: next } = button.dataset;
  if (next) {
    mode = next;
    $$("[data-mode]").forEach((b) => b.classList.toggle("active", b === button));
    paint();
    return;
  }
  switch (act) {
    case "close":
      dlg.close();
      break;
    case "settings":
      settings();
      break;
    case "recheck":
      await refresh(true);
      settings();
      break;
    case "probe": {
      const status = $("#probeStatus"),
        select = $("#selectModel"),
        probeModel = select.value,
        start = performance.now();
      const seconds = () => Math.floor((performance.now() - start) / 1000);
      status.textContent = "Waiting for NVIDIA to reply…";
      select.disabled = true;
      const timer = setInterval(() => {
        status.textContent = `Waiting for NVIDIA… ${seconds()}s elapsed. The test stops after ${D.probeTimeout}s.`;
      }, 1000);
      try {
        await api("probe", { model: probeModel });
        status.textContent = `${showModel(probeModel)} replied READY in ${((performance.now() - start) / 1000).toFixed(1)}s.`;
      } catch (err) {
        status.textContent = err.message;
        if (select.options.length > 1 && err.message.includes("timed out")) {
          status.textContent += " Choose another model above to try it instead.";
        }
      } finally {
        clearInterval(timer);
        select.disabled = false;
      }
      break;
    }
    case "save":
      if (!state.models.includes($("#selectModel").value)) {
        dlg.close();
        break;
      }
      setModel($("#selectModel").value);
      try {
        if (model === D.default) localStorage.removeItem(modelOverrideKey);
        else localStorage.setItem(modelOverrideKey, model);
      } catch {
        toast("The model will stay selected until you reload this tab.");
      }
      dlg.close();
      break;
    case "copy": {
      if (navigator.clipboard) await navigator.clipboard.writeText(D.revision);
      else {
        const field = document.createElement("textarea");
        field.value = D.revision;
        document.body.append(field);
        field.select();
        const ok = document.execCommand("copy");
        field.remove();
        if (!ok) {
          toast(D.revision);
          break;
        }
      }
      toast("Revision copied");
      break;
    }
    case "shuffle":
      await shuffle();
      break;
    case "new":
      reviewDialog();
      break;
    case "run":
    case "enqueue":
      await enqueue(button.dataset.intent);
      break;
    case "pause":
    case "cancel":
    case "start":
      await api(act, { id: Number(id) });
      await refresh(true);
      break;
    case "expand":
      expand();
      break;
    case "cluster":
    case "search":
      focusCluster(null);
      search(name);
      break;
    case "more":
      limit = limit === 8 ? 100 : 8;
      directory();
      break;
    case "reviews":
      go("reviews");
      break;
    case "jobfilter":
      jobFilter = type;
      reviews();
      break;
    case "filter":
      filter = type;
      findings();
      break;
    case "guide":
      modal(icon("flag") + "Priority guide", priorities());
      break;
    case "job":
      await job(+id);
      break;
    case "history":
      historyDialog();
      break;
    case "export":
      await download(+id);
      break;
    case "explain":
      modal(
        icon("network") + "Connections",
        "<p><strong>Callers</strong> are possible entry points. <strong>Calls</strong> point downstream. Matching uses method names, receiver types and HTTP paths. An endpoint can appear even if its verb differs.</p><p><strong>Similar</strong> shows up to 12 functions with matching names or overlapping identifiers across the project. Pi checks these leads against the source.</p>",
      );
      break;
    case "select":
      go("map");
      await choose(+id, true);
      break;
    case "relation":
      relation = type;
      connections();
      break;
    case "source": {
      const f = F[selected];
      await source(f.path, f.start, f.end);
      break;
    }
    case "evidence": {
      const line = Number(button.dataset.line);
      await source(button.dataset.path, line, line);
      break;
    }
  }
}
function listen() {
  installTips();
  document.addEventListener("click", async (e) => {
    if (e.target === dlg) {
      dlg.close();
      return;
    }
    const b = e.target.closest("button");
    if (!b || b.disabled) return;
    b.disabled = true;
    try {
      await action(b);
    } catch (err) {
      dlg.close();
      toast(err.message);
      refresh(true).catch(() => {});
    } finally {
      b.disabled = !model && ["new", "shuffle"].includes(b.dataset.do);
    }
  });
  addEventListener("hashchange", openPage);
  addEventListener("keydown", (e) => {
    if (dlg.open) return;
    if (e.key === "/") {
      e.preventDefault();
      search();
    }
    if (e.key === "Escape" && document.body.classList.contains("expanded")) expand();
  });
  const grid = $("#grid");
  grid.onclick = (e) => {
    if (e.target.dataset.fid) choose(+e.target.dataset.fid, true).catch((err) => toast(err.message));
  };
  grid.onkeydown = (e) => {
    const delta = { ArrowLeft: -1, ArrowRight: 1, ArrowDown: col, ArrowUp: -col }[e.key];
    if (delta) {
      e.preventDefault();
      const origin = pendingSelection ?? selected;
      choose(origin == null ? 0 : origin + delta);
    }
    if (e.key === "Enter") $("[data-do=source]")?.click();
  };
  $("#clusters").onpointerover = (e) => {
    if (e.pointerType !== "touch") focusCluster(e.target.closest("[data-name]")?.dataset.name);
  };
  $("#clusters").onpointerleave = () => focusCluster(null);
  new ResizeObserver(resizeMap).observe(grid);
}
async function init() {
  $$("[data-icon]").forEach((e) => (e.outerHTML = icon(e.dataset.icon)));
  D = await api("index");
  if (D.publicStudy) {
    const link = document.createElement("a");
    link.href = "/enterprise/";
    link.textContent = "Apache study";
    $("nav").append(link);
  }
  if (D.experiments) {
    const link = document.createElement("a");
    link.href = "/experiments";
    link.textContent = "Experiments";
    $("nav").append(link);
  }
  F = D.functions;
  areaByCluster = Object.fromEntries(D.clusters.map((c) => [c.name, c.area]));
  $("#commit").innerHTML = D.revision.slice(0, 7) + icon("copy");
  $("#stats").innerHTML =
    '<span data-help="A cluster is one app or service in this project.">' +
    D.clusters.length +
    ' clusters</span><span data-help="How many source files the map covers.">' +
    num(D.clusters.reduce((v, c) => v + c.files, 0)) +
    ' files</span><span data-help="A function is a piece of code that does one job. Each gets a block on the map.">' +
    num(F.length) +
    " functions</span>";
  $("#clusterCount").textContent = D.clusters.length;
  await refresh(true);
  $("main").hidden = false;
  $("#loading").hidden = true;
  openPage();
  listen();
  setInterval(() => {
    if (!document.hidden)
      refresh().catch(() => {
        state.disconnected = true;
        $("#connection").classList.remove("ready");
      });
  }, 2500);
}
init().catch((err) => {
  $("#loading").hidden = false;
  $("#loading").textContent = err.message;
  console.error(err);
});
