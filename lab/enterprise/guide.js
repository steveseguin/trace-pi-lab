"use strict";
const appGuide = (() => {
  let saved = "",
    selected = "",
    tab = "",
    offset = 0,
    serial = 0,
    timer;
  const query = (gen, args) => api("guide?" + new URLSearchParams({ generation: gen, ...args }));
  const label = (n, word) => fmt(n) + " " + word + (n === 1 ? "" : "s");
  const stateBadge = (s) =>
    chip(cap(s), s === "approved" ? "good" : s === "draft" ? "attention" : "");

  function init() {
    $("guide-gen").onchange = wrap(() => {
      saved = $("guide-gen").value;
      return reset();
    });
    $("guide-filter").onchange = wrap(() => reset());
    $("guide-search").oninput = () => {
      clearTimeout(timer);
      serial++;
      timer = setTimeout(
        wrap(() => reset()),
        180,
      );
    };
    for (const [id, delta] of [
      ["prev", -60],
      ["next", 60],
    ]) {
      $("guide-" + id).onclick = wrap(() => {
        offset += delta;
        selected = "";
        return load();
      });
    }
  }
  function reset(path = "") {
    clearTimeout(timer);
    offset = 0;
    tab = "";
    selected = path;
    return load();
  }
  function open(gen, path) {
    saved = gen === report.generation ? "" : gen;
    $("guide-filter").value = "all";
    $("guide-search").value = path;
    if (current === "guide") return reset(path);
    selected = path;
    tab = "";
    offset = 0;
    location.hash = "guide";
  }

  async function load() {
    const token = ++serial,
      gen = saved || report.generation;
    if (!report.generation) {
      $("guide-work").hidden = true;
      $("guide-gen").hidden = true;
      set("guide-totals");
      set("guide-cost");
      set("guide-empty", empty("Build a source index in Setup & Pi to start the guide."));
      return;
    }
    const options = Array.from($("map-gen").options, (o) => new Option(o.text, o.value));
    set("guide-gen", ...options);
    $("guide-gen").hidden = options.length < 2;
    $("guide-gen").value = saved;
    $("guide-download").href = "outline?generation=" + encodeURIComponent(gen);
    const search = $("guide-search").value.trim();
    const summary = await query(gen, { search, kind: $("guide-filter").value, offset });
    if (token !== serial) return;
    const { counts: c, files, usage: u, total } = summary;
    if (total <= offset && offset > 0) return reset();
    set(
      "guide-totals",
      chip(label(c.files, "file")),
      chip(label(c.functions, "function")),
      chip(label(c.drafts, "draft"), c.drafts ? "attention" : ""),
      chip(fmt(c.approved) + " approved", c.approved ? "good" : ""),
    );
    set(
      "guide-cost",
      para(
        "Documentation-only calls for this inventory · " +
          fmt(u.attempts) +
          " attempts · " +
          fmt(u.incomplete) +
          " incomplete · " +
          fmt(u.tokens) +
          " recorded tokens · " +
          money(u.estimatedUsd) +
          " estimated (" +
          fmt(u.priced) +
          " priced, " +
          fmt(u.unmetered) +
          " unmetered)",
      ),
    );
    set("guide-empty");
    if (c.indexed < c.files) {
      set(
        "guide-empty",
        box(
          "notice spread",
          fmt(c.files - c.indexed) + " files need indexing for function search.",
          button("Build index offline", async (e) => {
            const trigger = e.currentTarget;
            trigger.disabled = true;
            try {
              await api("guide/build", { generation: gen });
              await load();
            } finally {
              trigger.disabled = false;
            }
          }),
        ),
      );
    }
    $("guide-work").hidden = false;
    set(
      "guide-count",
      offset || total > 60
        ? offset + 1 + "–" + (offset + files.length) + " of " + fmt(total)
        : fmt(total),
    );
    $("guide-pages").hidden = total <= 60;
    $("guide-prev").disabled = !offset;
    $("guide-next").disabled = offset + files.length >= total;
    if (!files.some((f) => f.path === selected)) {
      selected = files[0]?.path || "";
      tab = "";
    }
    set(
      "guide-files",
      ...files.map((f) => {
        const b = button(
          "",
          () => {
            tab = "";
            selected = f.path;
            return read(gen, ++serial);
          },
          "file-pick",
        );
        const parts = f.path.split("/");
        b.dataset.path = f.path;
        b.append(
          node("b", parts.pop()),
          node("span", parts.join("/"), "file-dir"),
          box(
            "flex",
            node("span", label(f.functions || 0, "function"), "subtle"),
            ...(f.drafts ? [chip(label(f.drafts, "draft"), "attention")] : []),
            ...(f.approved ? [chip(fmt(f.approved) + " approved", "good")] : []),
          ),
        );
        return b;
      }),
    );
    if (!files.length) {
      set("guide-page", empty("No matching files. Try a different search or filter."));
      return;
    }
    await read(gen, token);
  }

  async function read(gen, token) {
    for (const b of $("guide-files").children)
      b.setAttribute("aria-pressed", b.dataset.path === selected);
    const data = await query(gen, { path: selected });
    if (token !== serial) return;
    const { path, state, symbols, notes, revision, links, facts } = data;
    const parts = path.split("/"),
      name = parts.pop(),
      content = box("guide-content"),
      tabs = box("guide-tabs flex");
    const sections = [
      ["Behavior", notes.length, () => behavior(data)],
      ["Functions", symbols.length, () => functions(data)],
      ["Connections", links.length + facts.length, () => connections(data)],
    ];
    const term = $("guide-search").value.trim().toLowerCase();
    if (!tab)
      tab =
        (term && !path.toLowerCase().includes(term)) || (!notes.length && symbols.length)
          ? "Functions"
          : "Behavior";
    function render() {
      for (const b of tabs.children) b.setAttribute("aria-pressed", b.dataset.name === tab);
      content.replaceChildren(...sections.find((s) => s[0] === tab)[2]());
    }
    for (const [name, count] of sections) {
      const b = button(name + " · " + fmt(count), () => {
        tab = name;
        render();
      });
      b.dataset.name = name;
      tabs.append(b);
    }
    set(
      "guide-page",
      box(
        "spread",
        box("", node("div", parts.join("/"), "subtle"), node("h2", name)),
        box(
          "flex",
          node("code", "@" + revision.slice(0, 9), "subtle"),
          chip(label(data.lines, "line")),
        ),
      ),
      ...(state === "partial"
        ? [para("The parser found errors. Some functions or steps may be missing.")]
        : []),
      tabs,
      content,
    );
    render();
  }

  function cite(data, line) {
    return button("L" + line, () => inspect(data, line), "guide-cite");
  }
  function description(data, n, jump = (at) => inspect(data, at)) {
    const anchor = (at) => button("L" + at, () => jump(at), "guide-cite");
    const { observed, line, steps, intent, assumptions } = n.note;
    const list = node("ol");
    list.append(...steps.map((s) => node("li", s)));
    const body = box(
      "guide-description",
      box("flex", node("small", "Observed behavior"), anchor(line)),
      node("div", observed),
      list,
      box("flex", node("small", "Stated intent"), ...(intent ? [anchor(intent.line)] : [])),
      node("div", intent?.text || "No explicit promise cited.", intent ? "" : "subtle"),
    );
    if (assumptions.length) {
      const ul = node("ul");
      ul.append(...assumptions.map((s) => node("li", s)));
      body.append(node("small", "Unverified assumptions"), ul);
    }
    return body;
  }
  function behavior(data) {
    if (!data.notes.length)
      return [
        empty("No Pi notes for this file yet. General reviews can draft them automatically."),
        para(
          "Use the Functions tab to follow the indexed steps. Run ./trace docs fill to preview missing regions.",
        ),
      ];
    return data.notes.map((n) =>
      box(
        "guide-note",
        box(
          "spread",
          box(
            "flex",
            stateBadge(n.state),
            node("b", "Lines " + n.first + "–" + n.last),
            node(
              "span",
              modelName(n.profile) + (n.origin === "fill" ? " · Backfill" : " · Review"),
              "subtle",
            ),
          ),
          button(data.generation === report.generation ? "Review note" : "View source", () =>
            inspect(data, n.note.line, n),
          ),
        ),
        description(data, n),
        ...(n.reason ? [para("Decision · " + n.reason)] : []),
      ),
    );
  }
  async function inspect(data, line, n) {
    const { generation, path } = data;
    const heading = node("b");
    let job, visibleLine;
    const goto = node("input");
    Object.assign(goto, { type: "number", min: 1, max: data.lines, required: true });
    goto.className = "guide-line";
    goto.setAttribute("aria-label", "Go to line");
    goto.onchange = wrap(() => goto.reportValidity() && jump(goto.valueAsNumber));
    const sourceButton = button("Open in Source", () => {
      $("dialog").close();
      return explorer.open(generation, "general", path, job, visibleLine);
    });
    let requested = 0;
    const code = node("pre", null, "code-window guide-code");
    code.tabIndex = 0;
    async function jump(at) {
      const ticket = ++requested;
      const r = await query(generation, { path, line: at });
      if (ticket !== requested) return;
      heading.textContent = path;
      goto.value = visibleLine = at;
      job = r.job;
      sourceButton.hidden = !job;
      code.replaceChildren();
      r.lines.forEach((s, i) => {
        const num = r.first + i;
        const row = node("span", null, "source-line" + (num === at ? " cited" : ""));
        row.append(node("span", num, "line-number"), s || " ");
        code.append(row);
      });
      code.scrollTop = code.scrollLeft = 0;
      if (code.isConnected) $("dialog").scrollTop = 0;
    }
    await jump(line);
    const parts = [
      box("spread", heading, box("flex", node("span", "Line", "subtle"), goto, sourceButton)),
      code,
    ];
    if (n) {
      parts.push(
        box(
          "flex",
          stateBadge(n.state),
          node("b", modelName(n.profile)),
          node("span", n.created + " UTC · " + n.gen.slice(0, 8), "subtle"),
        ),
        description(data, n, jump),
      );
      if (n.reason) parts.push(para("Last decision · " + n.reason));
      if (generation === report.generation) {
        const reason = node("textarea"),
          reasonLabel = node("label", "Evidence for this decision"),
          error = node("p");
        reason.maxLength = 1000;
        reason.required = true;
        reason.rows = 2;
        reasonLabel.append(reason);
        error.setAttribute("role", "alert");
        const actions = box("flex");
        for (const [state, title] of [
          ["approved", "Approve note"],
          ["draft", "Return to draft"],
          ["retired", "Retire note"],
        ]) {
          if (state === n.state) continue;
          actions.append(
            button(
              title,
              async () => {
                if (!reason.value.trim()) {
                  error.textContent = "Record what you checked first.";
                  reason.focus();
                  return;
                }
                for (const b of actions.children) b.disabled = true;
                try {
                  await api("guide/decide", {
                    generation,
                    note: n.id,
                    version: n.version,
                    state,
                    reason: reason.value,
                  });
                  $("dialog").close();
                } catch (e) {
                  error.textContent = e.message;
                  return;
                } finally {
                  for (const b of actions.children) b.disabled = false;
                }
                await load();
              },
              state === "approved" ? "primary" : "",
            ),
          );
        }
        parts.push(
          para(
            "Approval includes this note in Markdown and makes it available to connected reviews when enabled. Assumptions stay out of prompts.",
          ),
          reasonLabel,
          error,
          actions,
        );
      }
    }
    modal(n ? "Review behavior note" : "Pinned source", ...parts);
  }
  function functions(data) {
    if (!data.symbols.length)
      return [
        empty(
          data.state === "lines"
            ? "Line references only for this language."
            : "No named functions found.",
        ),
      ];
    const term = $("guide-search").value.trim().toLowerCase();
    const matches =
      term && !data.path.toLowerCase().includes(term)
        ? data.symbols.filter((s) => s.name.toLowerCase().includes(term))
        : [];
    const listed = matches.length ? matches : data.symbols;
    return [
      para(
        (matches.length
          ? fmt(matches.length) +
            " of " +
            fmt(data.symbols.length) +
            " functions match your search. "
          : "Steps extracted from source. ") + "Select a line to check the original code.",
      ),
      ...listed.map((s, i) => {
        const details = node("details", null, "guide-symbol");
        const summary = node("summary");
        summary.append(
          node("code", s.name + s.parameters),
          node("span", "L" + s.start + "–" + s.end, "subtle"),
        );
        details.append(summary);
        let built = false;
        function expand() {
          if (!details.open || built) return;
          built = true;
          if (!s.steps.length)
            details.append(box("flex", cite(data, s.start), "No steps extracted."));
          for (const [at, depth, op, text] of s.steps) {
            const value = node("code");
            value.append(node("b", op + " "), text);
            details.append(
              box(
                "guide-step",
                cite(data, at),
                node("span", "│ ".repeat(depth), "guide-indent"),
                value,
              ),
            );
          }
          if (s.truncated) details.append(para("Showing the first 48 steps."));
        }
        details.open = i === 0;
        details.ontoggle = expand;
        expand();
        return details;
      }),
    ];
  }
  function connections(data) {
    return [
      node("h3", "Recorded facts"),
      ...data.facts.map((f) => box("flex", cite(data, f.line), chip(f.kind), f.statement)),
      ...(!data.facts.length ? [para("No operator facts recorded for this file.")] : []),
      node("h3", "Possible connections"),
      para("Static analysis can miss or misidentify links. Check the source on both sides."),
      ...data.links.map((l) =>
        box(
          "guide-link flex",
          chip(l.direction === "in" ? "From" : "To"),
          node("span", l.kind, "subtle"),
          button(l.path, () => open(data.generation, l.path)),
          cite({ ...data, path: l.path }, l.line),
        ),
      ),
      ...(!data.links.length ? [empty("No connections indexed for this file.")] : []),
    ];
  }
  return { init, load, open };
})();
