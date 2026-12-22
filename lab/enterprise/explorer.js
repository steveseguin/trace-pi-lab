"use strict";

// Operator decisions never modify the original model answer or its countercheck.
function decisionSummary(item) {
  return ["confirmed", "dismissed"]
    .map((status) => {
      const n = Object.values(item.decisions).filter((d) => d.status === status).length;
      return n ? " · " + n + " " + status : "";
    })
    .join("");
}

function decisionEditor(item, index) {
  const label = index === null;
  const prior = label ? item.control : item.decisions[index];
  const status = node("select");
  status.setAttribute(
    "aria-label",
    label ? "Independent packet label" : "Decision for claim " + (index + 1),
  );
  for (const value of label ? ["unlabeled", "clean", "faulty"] : ["open", "confirmed", "dismissed"])
    status.append(new Option(cap(value), value));
  status.value = prior?.status || (label ? "unlabeled" : "open");
  const note = node("textarea");
  note.rows = 2;
  note.maxLength = 2000;
  note.placeholder = label
    ? "What independent check supports this label?"
    : "How did you reproduce or rule out this claim?";
  note.setAttribute(
    "aria-label",
    label ? "Evidence for packet label" : "Evidence for claim " + (index + 1),
  );
  note.value = prior?.note || "";
  const message = node("span", prior ? "Saved " + prior.reviewed + " UTC" : "", "subtle");
  message.setAttribute("role", "status");
  const save = button(label ? "Save label" : "Save decision", async () => {
    save.disabled = status.disabled = note.disabled = true;
    try {
      const result = await api(label ? "control" : "decision", {
        generation: item.generation,
        plan: item.plan,
        job: item.job,
        attempt: item.tries,
        ...(label ? {} : { claim: index }),
        version: (label ? item.control : item.decisions[index])?.version || 0,
        status: status.value,
        note: note.value,
      });
      if (label) {
        item.control = result;
        save.closest("details").querySelector("summary").textContent =
          "Independent packet label · " + result.status;
      } else item.decisions[index] = result;
      message.textContent = "Saved · " + result.status + " · " + result.reviewed + " UTC";
    } catch (e) {
      message.textContent = e.message;
      return;
    } finally {
      save.disabled = status.disabled = note.disabled = false;
    }
    await refresh();
    if (current === "results") await records(false);
    else await loadView();
  });
  return box(
    label ? "control-label" : "decision",
    box("flex", node("b", label ? "Packet label" : "Operator decision"), status, save),
    note,
    message,
  );
}

const explorer = (() => {
  let requestId = 0,
    timer,
    pages = [],
    after = "",
    next = null,
    selection,
    pending;
  let wrapLines = true;
  let initialized = false;
  const claims = (n) => fmt(n) + (n === 1 ? " claim" : " claims");
  const label = (s) => (s === "bug" ? "Flagged" : cap(s));
  const state = (s) => (["clean", "pending", "bug"].includes(s) ? s : "uncertain");
  const model = () => selectedInventory("map-gen");
  const pass = () => $("map-pass").value;

  function init() {
    $("map-gen").onchange = $("map-pass").onchange = wrap(() => {
      pages = [];
      after = "";
      pending = { path: selection?.path };
      return load();
    });
    $("map-kind").onchange = wrap(() => reset());
    $("map-search").oninput = () => {
      clearTimeout(timer);
      requestId++;
      timer = setTimeout(
        wrap(() => reset()),
        180,
      );
    };
    $("map-prev").onclick = wrap(() => {
      after = pages.pop() || "";
      selection = null;
      return load();
    });
    $("map-more").onclick = wrap(() => {
      pages.push(after);
      after = next;
      selection = null;
      return load();
    });
  }

  function open(gen, reviewPass, path = "", job = 0, line = 0, card = null) {
    $("map-gen").value = gen === report.generation ? "" : gen;
    $("map-pass").value = reviewPass;
    $("map-search").value = path;
    $("map-kind").value = "all";
    pending = { generation: gen, pass: reviewPass, path, job, line, card };
    selection = null;
    pages = [];
    after = "";
    if (current === "source") return load();
    location.hash = "source";
  }

  function leave() {
    requestId++;
    clearTimeout(timer);
    pending = null;
    if (selection) selection.card = null;
  }

  function reset() {
    pages = [];
    after = "";
    pending = {};
    selection = null;
    return load();
  }

  async function load() {
    $("outline").hidden = !model();
    if (model()) $("outline").href = "outline?generation=" + model().generation;
    clearTimeout(timer);
    const id = ++requestId;
    const h = model();
    if (!initialized && !pending && h) {
      const q = h.queues
        .filter((q) => q.prepared && q.scope === "source")
        .sort((a, b) => (b.answered || 0) - (a.answered || 0));
      if (q.length) $("map-pass").value = q[0].pass;
    }
    if (h) initialized = true;
    const chosen = pending || (selection?.generation === h?.generation ? selection : null);
    pending = null;
    $("map-pages").hidden = true;
    set("map-files");
    if (!h) {
      set("chunk-view", empty("Build the inventory in Setup & Pi to explore source."));
      return;
    }
    const params = {
      generation: h.generation,
      pass: pass(),
      after,
      search: $("map-search").value,
      kind: $("map-kind").value,
    };
    set("chunk-view", empty("Loading source files…"));
    let data;
    try {
      data = await api("source-files?" + new URLSearchParams(params));
    } catch (e) {
      if (id !== requestId) return;
      set("chunk-view", empty("Files unavailable. Choose Refresh to retry."));
      throw e;
    }
    if (id !== requestId || current !== "source") return;
    next = data.next;
    $("map-prev").disabled = !pages.length;
    $("map-more").disabled = !next;
    $("map-pages").hidden = !next && !pages.length;
    if (!data.files.length) {
      set(
        "chunk-view",
        empty(
          data.prepared
            ? "No matching chunks. Try another filter or search term. Empty files have no chunks."
            : "This pass has not been prepared in this inventory.",
        ),
      );
      return;
    }
    const selected = data.files.find((f) => f.path === chosen?.path);
    set(
      "map-files",
      ...data.files.map((f) => {
        const b = button("", () => show(f.path), "file-pick");
        b.dataset.path = f.path;
        const parts = f.path.split("/");
        const name = parts.pop();
        const progress = node("progress");
        progress.max = f.chunks;
        progress.value = f.answered;
        progress.setAttribute("aria-label", f.path + " answered chunks");
        b.append(
          box(
            "spread",
            node("b", name),
            f.flagged ? chip(fmt(f.flagged) + " flagged", "attention") : "",
          ),
          node("span", parts.join("/"), "file-dir"),
          progress,
          node(
            "span",
            fmt(f.answered) + "/" + fmt(f.chunks) + " chunks · " + fmt(f.lines) + " lines",
            "subtle",
          ),
        );
        return b;
      }),
    );
    const first = selected || data.files.find((f) => f.flagged) || data.files[0];
    const target = selected && chosen.generation === h.generation && chosen.pass === pass();
    return target ? show(first.path, chosen.job, chosen.line, chosen.card) : show(first.path);
  }

  async function show(path, job = 0, line = 0, card = null) {
    const id = ++requestId;
    const params = { generation: model().generation, pass: pass(), path, job };
    for (const b of $("map-files").children) {
      b.setAttribute("aria-pressed", String(b.dataset.path === path));
      if (b.dataset.path === path) {
        const list = $("map-files");
        const top = b.getBoundingClientRect().top - list.getBoundingClientRect().top;
        if (top < 0 || top + b.offsetHeight > list.clientHeight) list.scrollTop += top;
      }
    }
    let data;
    set("chunk-view", empty("Loading pinned source…"));
    try {
      data = await api("source-chunk?" + new URLSearchParams(params));
    } catch (e) {
      if (id !== requestId) return;
      set("chunk-view", empty("Chunk unavailable. Choose Refresh to retry."));
      throw e;
    }
    if (id !== requestId || current !== "source") return;
    selection = { ...params, job: data.record.job, line, card };
    render(data, line, card);
  }

  function strip(chunks, index, path) {
    const controls = box("chunk-strip");
    const start = Math.max(0, Math.min(index - 18, chunks.length - 36));
    for (const [i, c] of chunks.slice(start, start + 36).entries()) {
      const text =
        label(c.state) +
        " · L" +
        c.first +
        "–" +
        c.last +
        (c.candidates ? " · " + claims(c.candidates) : "");
      const b = button("", () => show(path, c.job), "slice " + state(c.state));
      b.title = text;
      b.setAttribute("aria-label", "Chunk " + (start + i + 1) + " · " + text);
      b.setAttribute("aria-pressed", String(index === start + i));
      b.append(node("b", start + i + 1), node("span", text));
      controls.append(b);
    }
    return controls;
  }

  // Token colors are presentational. Always insert source and model text as text nodes.
  function codeLine(text) {
    const code = node("span");
    const parts = text.split(
      /(\/\/.*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:class|interface|import|export|from|let|var|const|async|await|function|return|throw|new|if|else|for|while|try|catch|public|private|void|true|false|null|def|in)\b)/g,
    );
    parts.forEach((part, i) => {
      if (part)
        code.append(
          i % 2
            ? node(
                "span",
                part,
                part.startsWith("//") ? "comment" : /^['"]/.test(part) ? "string" : "keyword",
              )
            : part,
        );
    });
    return code;
  }

  function render(data, requestedLine, card) {
    const { record: item, chunks, generation } = data;
    item.generation = generation;
    const index = chunks.findIndex((c) => c.job === item.job);
    const c = chunks[index];
    const jump = (n) => show(item.path, chunks[n].job);
    const prev = button("←", () => jump(index - 1));
    const more = button("→", () => jump(index + 1));
    prev.disabled = index === 0;
    more.disabled = index + 1 === chunks.length;
    prev.setAttribute("aria-label", "Previous chunk");
    more.setAttribute("aria-label", "Next chunk");
    const nav = box("flex", prev, node("b", "Chunk " + (index + 1) + " / " + chunks.length), more);
    if (chunks.length > 36) {
      const field = node("input");
      Object.assign(field, { type: "number", min: 1, max: chunks.length, value: index + 1 });
      field.setAttribute("aria-label", "Jump to chunk");
      field.onchange = wrap(
        () => field.reportValidity() && field.value && jump(Number(field.value) - 1),
      );
      nav.append(field);
    }
    const nextBug = chunks.findIndex((v, i) => i > index && v.state === "bug");
    const flagged = nextBug < 0 ? chunks.findIndex((v) => v.state === "bug") : nextBug;
    if (flagged >= 0 && flagged !== index)
      nav.append(button("Next flagged", () => jump(flagged), "queue-link"));
    nav.append(button("Read guide", () => appGuide.open(generation, item.path)));
    const top = node("article", null, "file-head");
    top.append(
      box("spread", node("h2", item.path), node("code", "@" + item.revision.slice(0, 10))),
      box(
        "spread",
        node(
          "span",
          (card ? "Sweep · " : "") +
            fmt(data.reviewed) +
            " / " +
            fmt(data.lines) +
            " lines reviewed · " +
            claims(chunks.reduce((n, v) => n + v.candidates, 0)),
          "subtle",
        ),
        nav,
      ),
      strip(chunks, index, item.path),
    );
    const lineMap = new Map();
    const code = node("pre", null, "code-window");
    code.tabIndex = 0;
    code.setAttribute("aria-label", "Pinned source for selected chunk");
    const lines = data.source.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/);
    lines.slice(0, item.last - item.first + 1).forEach((s, i) => {
      const num = item.first + i;
      const flagged = item.findings.some((f) => f.line === num);
      const gutter = node("span", num, "line-number");
      const line = node("span", null, "source-line" + (flagged ? " cited" : ""));
      line.append(gutter, codeLine(s));
      code.append(line);
      lineMap.set(num, line);
    });
    function focusLine(num) {
      const line = lineMap.get(num);
      if (!line) return;
      for (const v of lineMap.values()) v.classList.toggle("focused", line === v);
      code.scrollTop = line.offsetTop - code.clientHeight / 3;
      code.scrollLeft = 0;
    }
    const receipt = item.attempts.at(-1);
    const toggle = button(
      "Wrap lines",
      () => {
        wrapLines = !wrapLines;
        updateWrap();
      },
      "wrap-lines",
    );
    function updateWrap() {
      const selected = code.querySelector(".focused");
      code.classList.toggle("wrapped", wrapLines);
      toggle.setAttribute("aria-pressed", String(wrapLines));
      if (selected) code.scrollTop = selected.offsetTop - code.clientHeight / 3;
    }
    updateWrap();
    const source = box(
      "source-panel",
      box(
        "spread code-bar",
        node("b", "L" + c.first + "–" + c.last),
        node("span", data.fragment ? "Partial line · characters " + (c.lo + 1) + "–" + c.hi : ""),
        toggle,
        chip(label(c.state), c.state === "clean" ? "good" : c.state === "bug" ? "attention" : ""),
      ),
      code,
    );
    const verdict = box(
      "verdict",
      node("small", "Sweep review · " + item.pass),
      node("h2", receipt ? modelName(receipt) : "Awaiting review"),
      node(
        "div",
        receipt
          ? (receipt.metered ? fmt(receipt.tokens) + " tokens" : "Unmetered") +
              (item.tries === 1 ? " · 1 attempt" : " on last of " + item.tries + " attempts")
          : "No attempts yet",
        "subtle",
      ),
    );
    if (card) verdict.prepend(card);
    for (const [i, f] of item.findings.entries()) {
      const b = button(
        "",
        () => {
          focusLine(f.line);
          if (code.getBoundingClientRect().bottom < 80) code.scrollIntoView({ block: "center" });
        },
        "cite",
      );
      b.append(
        node("b", f.priority + " · L" + f.line + " · " + (item.decisions[i]?.status || "open")),
        node("span", f.title),
      );
      verdict.append(b);
    }
    if (item.summary) verdict.append(para(item.summary));
    verdict.append(button("Evidence & decisions", () => inspect(item), "primary"));
    const content = [top, box("debugger", source, verdict)];
    if (data.matches.length) {
      const peers = node("article", null, "peers");
      peers.append(
        node("h2", "Same prompt in other inventories"),
        box(
          "flex",
          ...data.matches.map((m) => {
            const b = button("", () => open(m.generation, item.pass, item.path, m.job));
            b.append(
              node("b", modelName(m)),
              node(
                "span",
                label(m.state) +
                  " · " +
                  claims(m.candidates || 0) +
                  " · " +
                  (m.tokens ? fmt(m.tokens) + " tokens" : "Unmetered"),
              ),
            );
            return b;
          }),
        ),
      );
      content.push(peers);
    }
    set("chunk-view", ...content);
    if (lineMap.has(requestedLine)) focusLine(requestedLine);
    else if (item.findings.length) focusLine(item.findings[0].line);
  }

  return { init, open, load, leave };
})();
