"use strict";

const leadLab = (() => {
  let batch = "",
    generation,
    offset = 0,
    ticket = 0;
  function sample() {
    const input = $("lead-sample");
    if (!input.checkValidity()) throw Error("Enter a whole sample size from 0 to 20,000. Use 0 for all cases.");
    return input.valueAsNumber;
  }
  const who = (p) => modelName({ worker: "pi", ...p }) + (p.port ? " · port " + p.port : "");
  const field = (title, element) => {
    const l = node("label", title);
    l.append(element);
    return l;
  };
  function select(choices, current) {
    const s = node("select");
    choices.forEach(([v, t]) => s.add(new Option(t, v)));
    s.value = current;
    return s;
  }
  function toggle(title, ...parts) {
    const d = node("details");
    d.append(node("summary", title), ...parts);
    return d;
  }
  function evidence(s) {
    const n = node("p", s, "lead-claim");
    return n;
  }
  function reset() {
    offset = 0;
    $("lead-filter").value = "all";
    $("lead-search").value = "";
    $("lead-sample").value = "0";
  }
  function init() {
    $("lead-import").onclick = () => $("lead-file").click();
    $("lead-example").onclick = () => {
      const a = node("a");
      a.href =
        "data:text/csv;charset=utf-8," +
        encodeURIComponent(
          "id,repo,file,startLine,endLine,priority,description,model\ncase-1,stock,stock.js,3,3,P3,Shipping weight in grams is subtracted as kilograms,example\n",
        );
      a.download = "example-findings.csv";
      a.click();
    };
    $("lead-file").onchange = wrap(preview);
    $("lead-export").onclick = wrap(async () =>
      download(
        await api("leads?" + new URLSearchParams({ batch, sample: sample(), export: 1 })),
        "private-findings",
      ),
    );
    $("lead-plan").onclick = wrap(plan);
    $("lead-batch").onchange = wrap(() => {
      batch = $("lead-batch").value;
      reset();
      return load();
    });
    $("lead-filter").onchange = $("lead-sample").onchange = wrap(() => {
      offset = 0;
      return load();
    });
    let timer;
    $("lead-search").oninput = () => {
      clearTimeout(timer);
      ticket++;
      offset = 0;
      timer = setTimeout(wrap(load), 200);
    };
    $("lead-prev").onclick = wrap(() => {
      offset = Math.max(0, offset - 40);
      return load();
    });
    $("lead-next").onclick = wrap(() => {
      offset += 40;
      return load();
    });
  }
  async function preview() {
    const f = $("lead-file").files[0];
    $("lead-file").value = "";
    if (!f) return;
    if (f.size > 7000000) throw Error("Use ./trace leads import for larger reports up to 24 MB.");
    const payload = { name: f.name, generation, text: await f.text() };
    const result = await api("leads/preview", payload);
    if (current !== "leads" || generation !== payload.generation) return;
    const message = node("p");
    message.setAttribute("role", "alert");
    const save = button(
      result.existing ? "Open existing report" : "Save report",
      async () => {
        save.disabled = true;
        let saved;
        try {
          saved = await api("leads/import", { ...payload, expected: result.batch });
        } catch (e) {
          message.textContent = e.message;
          save.disabled = false;
          return;
        }
        if (generation !== payload.generation) {
          message.textContent = "Report saved for the previous inventory. Reopen that snapshot to inspect it.";
          return;
        }
        batch = saved.batch;
        reset();
        if (save.isConnected) $("dialog").close();
        await load();
      },
      "primary",
    );
    modal(
      "Preview findings",
      node("b", f.name),
      para(
        fmt(result.rows) +
          " rows · " +
          fmt(result.unique) +
          " distinct cases · " +
          fmt(result.ready) +
          " mapped · " +
          fmt(result.regions) +
          " blind review regions",
      ),
      ...Object.entries(result.mapping).map(([k, n]) => kv(cap(k), fmt(n))),
      para(
        "A location uses the supplied line number without a matching revision or snippet. Only pinned, relocated and location matches enter the review queue.",
      ),
      ...result.examples.map((i) =>
        box("lead-row", node("b", i.path + " · L" + i.first), evidence(i.claim.slice(0, 220))),
      ),
      para("Imports stay in the local database. This step makes no model calls."),
      message,
      save,
    );
  }
  async function load() {
    const currentTicket = ++ticket;
    if (generation !== report.generation) {
      batch = "";
      reset();
      generation = report.generation;
    }
    $("lead-import").disabled = $("lead-file").disabled = !generation;
    $("lead-plan").disabled = true;
    set("lead-workload");
    const params = new URLSearchParams({
      sample: sample(),
      offset,
      kind: $("lead-filter").value,
      search: $("lead-search").value,
    });
    if (batch) params.set("batch", batch);
    const r = generation ? await api("leads?" + params) : {};
    if (currentTicket !== ticket || current !== "leads") return;
    $("lead-options").hidden = $("lead-cases").hidden = !r.batch;
    $("lead-metrics").hidden = !r.scores?.length;
    $("lead-yield").hidden = !r.scores?.some((s) => s.confirmedCauses);
    if (!r.batch) {
      set(
        "lead-help",
        ...(!generation
          ? [para("Build an index before importing findings."), link("Open Setup & Pi →", "#setup")]
          : [
              para(
                "Choose a JSON, JSONL, CSV, TSV, Markdown table or SARIF report. Trace uses the indexed source and keeps the original reports private.",
              ),
              node("pre", "id,repo,file,startLine,endLine,priority,description,model"),
              para(
                "Include a revision or snippet when possible. Preview matched, moved and missing locations before saving. No model runs during import.",
              ),
            ]),
      );
      return;
    }
    batch = r.batch;
    set("lead-help");
    set("lead-batch", ...r.batches.map((b) => new Option(b.name + " · " + b.id.slice(0, 8), b.id)));
    $("lead-batch").value = batch;
    const c = r.counts;
    if (r.blindRegions) {
      const calls = (n) => fmt(n) + (n === 1 ? " call" : " calls");
      set(
        "lead-workload",
        node("b", "Fresh review per model"),
        " · " + calls(r.blindRegions) + " for blind discovery or " + calls(c.ready) +
          " to verify individual claims. Existing answers and batch limits can reduce these totals.",
      );
    }
    set(
      "lead-overview",
      chip(fmt(c.rows || 0) + " rows"),
      chip(fmt(r.unique) + " cases"),
      ...(r.selection ? [chip("Sample v" + r.selection.version + " · " + r.selection.id.slice(0, 12))] : []),
      chip(fmt(c.ready || 0) + " mapped", "good"),
      chip(fmt(c.unmapped || 0) + " unmapped", c.unmapped ? "attention" : ""),
      chip(fmt(c.confirmed || 0) + " confirmed", "good"),
      chip(fmt(c.rejected || 0) + " rejected"),
      ...(c.incomplete ? [button("Incomplete calls · " + fmt(c.incomplete), () => {
        $("lead-filter").value = "incomplete";
        $("lead-filter").dispatchEvent(new Event("change"));
      }, "queue-link")] : []),
      ...(r.factEvidence ? [chip("Operator context enabled", "attention")] : []),
      ...(r.booleanEvidence ? [chip("Boolean context enabled")] : []),
      chip(
        fmt(c.disputed || 0) + (c.disputed === 1 ? " disagreement" : " disagreements"),
        c.disputed ? "attention" : "",
      ),
    );
    $("lead-plan").disabled = !c.ready;
    set(
      "lead-table",
      r.items.length
        ? table(
            [
              "Finding",
              "Decision",
              ...r.scores.map((s) =>
                box("", node("b", cap(s.mode)), node("div", who(s.profile), "subtle")),
              ),
            ],
            r.items.map((i) => [
              box(
                "",
                button(i.claim.split("\n")[0].slice(0, 125), () => inspect(i.id), "queue-link"),
                node(
                  "div",
                  i.path +
                    " · L" +
                    i.first +
                    " · " +
                    i.priority +
                    " · " +
                    i.mapping +
                    (i.copies > 1 ? " · ×" + i.copies : ""),
                  "subtle",
                ),
              ),
              box(
                "",
                chip(cap(i.status), i.status === "confirmed" ? "good" : ""),
                ...(i.disputed ? [node("div", "Disputed", "subtle")] : []),
              ),
              ...i.labels.map((v) =>
                v
                  ? chip(
                      cap(v),
                      ["same", "supported"].includes(v)
                        ? "good"
                        : ["check match", "uncertain", "incomplete", "interrupted"].includes(v)
                          ? "attention"
                          : "",
                    )
                  : "—",
              ),
            ]),
          )
        : empty("No cases match this selection."),
    );
    set(
      "lead-range",
      r.total
        ? fmt(offset + 1) + "–" + fmt(offset + r.items.length) + " of " + fmt(r.total)
        : "0 cases",
    );
    $("lead-prev").disabled = !offset;
    $("lead-next").disabled = offset + r.items.length >= r.total;
    metrics(r);
  }
  function reliability(s) {
    const valid = s.attempts - s.failedAttempts;
    const context = s.measured
      ? fmt(s.limitHits) + " context hits · " + fmt(s.compactions) + " compactions" +
        (s.measured < s.attempts ? " *" : "")
      : "Context usage unknown";
    return box(
      "lead-row",
      box("spread", node("b", who(s.profile)), chip(cap(s.mode))),
      box(
        "flex",
        chip(fmt(valid) + " / " + fmt(s.attempts) + " valid replies", s.failedAttempts ? "" : "good"),
        chip(fmt(s.abstentions) + " uncertain"),
        ...Object.entries(s.failures).map(([k, n]) => chip(fmt(n) + " × " + k, "attention")),
      ),
      node("div", context, "subtle"),
    );
  }
  function metrics(r) {
    const rate = (a, b) => fraction(a || 0, (a || 0) + (b || 0));
    if (!$("lead-yield").hidden) {
      const results = table(
        ["Reviewer", "Mode", "Causes matched", "Per 1M tokens", "USD / cause", "Needs matching"],
        r.scores.map((s) => [
          who(s.profile), cap(s.mode), fraction(s.matchedCauses, s.confirmedCauses),
          s.causesPerMillionTokens == null ? "—" : s.causesPerMillionTokens.toFixed(1),
          money(s.estimatedUsdPerCause), fmt(s.awaitingMatch),
        ]),
      );
      set("lead-yield", box("spread", node("h2", "Cost per confirmed cause"),
        button("Full comparison ↓", () => $("lead-metrics").scrollIntoView(), "queue-link")), results,
        para("Each named cause counts once per reviewer and mode. Blind measures discovery. Verify and challenge show the claim. Rates include all attempts in the sample and stay blank for reused or unmetered work. Costs are estimates."));
    }
    const parts = [
      node("h2", "Model comparison"),
      para(
        "Blind reviews see the source and enabled context. Match each flag to the reported cause before scoring. Verify and challenge reviews also see the claim. Hit rates count every attempted confirmed case in the denominator, including abstentions and failures. False flag rates use decisive answers on independently rejected cases.",
      ),
      table(
        [
          "Model",
          "Mode",
          "Cases",
          "Hits on confirmed",
          "Flags on rejected",
          "Unresolved",
          "Reused",
          "New calls",
          "New tokens",
          "Est. USD",
          "Mean time",
        ],
        r.scores.map((s) => [
          box("", node("b", who(s.profile)), node("div", s.profile.provider, "subtle")),
          cap(s.mode),
          fmt(s.seen),
          fraction(s.hits, s.confirmed),
          rate(s.falseFlags, s.cleared),
          fmt(s.unresolved || 0),
          fmt(s.reused || 0),
          fmt(s.attempts || 0),
          s.attempts ? tokenTotal(s) : "—",
          money(s.estimatedUsd) + (s.priced && s.priced < s.attempts ? " *" : ""),
          s.timed ? fmt(Math.round((s.seconds / s.timed) * 100) / 100) + " s" : "—",
        ]),
      ),
      para(
        "Unresolved includes abstentions, interruptions and flags awaiting a cause match. One region can cover several reports. Usage counts each new request once in this selection. A star marks a partial total.",
      ),
    ];
    if (r.scores.some((s) => s.failedAttempts || s.abstentions || s.limitHits)) {
      parts.push(
        node("h3", "Call reliability"),
        box("lead-reliability", ...r.scores.filter((s) => s.attempts).map(reliability)),
        para(
          "Valid replies include uncertain answers. Counts include new attempts and retries. The Incomplete calls filter shows cases whose latest attempt for a reviewer and mode still needs attention.",
        ),
      );
    }
    if (r.pairs.length) {
      parts.push(
        node("h3", "Matched cases"),
        table(
          [
            "Mode",
            "Model A",
            "Model B",
            "Both right",
            "A only",
            "B only",
            "Both wrong",
            "Unresolved",
          ],
          r.pairs.map((p) => [
            cap(r.scores[p.a].mode),
            who(r.scores[p.a].profile),
            who(r.scores[p.b].profile),
            ...[p.both, p.aOnly, p.bOnly, p.neither, p.unresolved].map((n) => fmt(n || 0)),
          ]),
        ),
        para(
          "Same prompt and mode, with an independent decision. These cases came from an existing report. Results measure performance on that selection only.",
        ),
      );
    }
    set("lead-metrics", ...parts);
  }
  function sourceCard(item, restore) {
    const range = "L" + item.first + (item.last === item.first ? "" : "–" + item.last);
    const card = box(
      "source-finding",
      node("small", "Findings Lab · " + range),
      node("h2", item.claim.split("\n")[0].slice(0, 125)),
      chip(cap(item.grade.status)),
    );
    // Detail returns newest first per mode. Retries aren't independent votes.
    const seen = new Set();
    for (const c of item.reviews) {
      const key = JSON.stringify([c.profile, c.mode]);
      if (seen.has(key)) continue;
      seen.add(key);
      card.append(
        box(
          "finding-vote",
          node("b", cap(c.mode) + " · " + cap(c.label)),
          node("div", who(c.profile), "subtle"),
        ),
      );
    }
    card.append(
      button("Return to finding", restore, "queue-link"),
      para("Targeted checks do not count toward sweep coverage."),
    );
    return card;
  }
  async function inspect(issue) {
    const source = batch;
    const item = await api("leads?" + new URLSearchParams({ batch: source, issue }));
    const grade = item.grade;
    const parts = [
      node("b", item.path + " · L" + item.first + "–" + item.last + " · " + item.mapping),
      evidence(item.claim),
      toggle(
        "Original rows (" + fmt(item.occurrences.length) + ")",
        node("pre", JSON.stringify(item.occurrences, null, 2)),
      ),
    ];
    if (item.lines.length) {
      const code = node("pre");
      for (const [n, line] of item.lines) {
        const text = String(n).padStart(5) + "  " + line;
        code.append(n >= item.first && n <= item.last ? node("mark", text) : text + "\n");
      }
      parts.push(code);
      if (item.job)
        parts.push(
          button("Open source →", () => {
            $("dialog").close();
            const card = sourceCard(item, () => {
              location.hash = "leads";
              // Reuse the original form, including drafts and its grade version.
              modal("Inspect finding", ...parts);
            });
            explorer.open(item.generation, "behavior", item.path, item.job, item.first, card);
          }),
        );
    } else
      parts.push(
        para(
          "Excluded from automated review. Check the original path, revision, line span or snippet and import a corrected report.",
        ),
      );
    const matches = {};
    if (item.reviews.length) parts.push(node("h3", "Model answers"));
    for (const c of item.reviews) {
      const row = box(
        "lead-row",
        box("spread", node("b", who(c.profile) + " · " + cap(c.mode)), chip(cap(c.label))),
        evidence(
          c.summary || c.checks?.[0]?.reason || c.validation || c.failure || c.metrics?.status || "No answer",
        ),
        node(
          "div",
          (c.reused ? "Reused · " : "") +
            (c.metered ? fmt(c.metrics.tokens) + " tokens" : "Unmetered") +
            (c.failure && c.metrics?.lastStatus ? " · HTTP " + c.metrics.lastStatus : "") +
            (c.metrics?.budget?.output ? " · output cap " + fmt(c.metrics.budget.output) : "") +
            (c.metrics?.seconds != null ? " · " + fmt(c.metrics.seconds) + " s" : "") +
            " · attempt " +
            c.attempt,
          "subtle",
        ),
      );
      for (const f of c.findings || [])
        row.append(
          toggle(
            "L" + f.line + " · " + f.title,
            ...["trigger", "expected", "actual", "impact"].map((k) => kv(cap(k), f[k])),
          ),
        );
      if (c.mode === "blind" && c.verdict === "bug") {
        const pick = select(
          [
            ["", "Needs review"],
            ["same", "Same failure"],
            ["different", "Different issue"],
          ],
          grade.matches?.[c.id] || "",
        );
        matches[c.id] = pick;
        row.append(field("Did any flag identify this cause?", pick));
      }
      parts.push(row);
    }
    const status = select(
      ["open", "confirmed", "rejected", "uncertain"].map((t) => [t, cap(t)]),
      grade.status,
    );
    const severity = select(
      [["", "Unrated"], ...["P1", "P2", "P3", "P4"].map((k) => [k, k])],
      grade.severity || "",
    );
    const cause = node("input"),
      note = node("textarea");
    cause.value = grade.cause || "";
    cause.placeholder = "Optional shared cause ID";
    note.value = grade.note || "";
    note.placeholder = "Reproduction, counterexample or missing evidence";
    const msg = node("p");
    msg.setAttribute("role", "alert");
    parts.push(
      node("h3", "Independent decision"),
      box(
        "lead-row",
        box(
          "flex",
          field("Decision", status),
          field("Actual severity", severity),
          field("Cause", cause),
        ),
        field("Evidence", note),
        msg,
        button(
          "Save decision",
          async () => {
            try {
              const choices = Object.fromEntries(
                Object.entries(matches)
                  .map(([k, s]) => [k, s.value])
                  .filter(([, v]) => v),
              );
              await api("leads/grade", {
                batch: source,
                issue,
                version: grade.version,
                status: status.value,
                severity: severity.value,
                cause: cause.value,
                note: note.value,
                matches: choices,
              });
              $("dialog").close();
              await load();
            } catch (e) {
              msg.textContent = e.message;
            }
          },
          "primary",
        ),
      ),
    );
    if (item.history.length)
      parts.push(
        toggle(
          "Decision history",
          ...item.history.map((g) => kv(g.reviewed + " · " + g.status, g.note)),
        ),
      );
    modal("Inspect finding", ...parts);
  }
  function plan() {
    if (!profile || profile.provider !== "local" || $("run").disabled) {
      modal(
        "Plan a review",
        para($("ready").textContent || "Finish the active operation first."),
        para(
          "The dashboard runs local models only. For multiple models or an approved hosted run, use the CLI from this installation.",
        ),
        node("pre", "./trace --db <database> leads run --help"),
      );
      return;
    }
    const mode = select(
      [
        ["blind", "Blind discovery"],
        ["verify", "Verify a claim"],
        ["challenge", "Challenge with wider context"],
        ["disputed", "Challenge disputed or uncertain verifications"],
      ],
      "blind",
    );
    const limits = $("limits"),
      settings = Object.fromEntries(
        [...limits.querySelectorAll("input[name]")].map((e) => [e.name, e.valueAsNumber]),
      );
    delete settings.recover_output;
    settings.direct_worker = directWorker();
    const source = batch,
      n = sample(),
      gen = generation;
    const msg = node("p");
    msg.setAttribute("role", "alert");
    const label = node("p");
    mode.onchange = () => {
      label.textContent =
        mode.value === "blind"
          ? "Review each source region without showing the report. Reuse matching independent answers when available."
          : "Send each selected claim with the pinned source. Keep model opinions separate from independent decisions.";
    };
    mode.onchange();
    modal(
      "Plan a review",
      kv("Report", $("lead-batch").selectedOptions[0].text),
      kv("Selection", n ? "Sample up to " + n + " cases" : "All mapped cases"),
      $("lead-workload").textContent,
      field("Mode", mode),
      label,
      kv("Local model", profile.model + " · port " + profile.port),
      kv("Worker", workerName()),
      kv("Max calls", fmt(settings.count)),
      kv("Workers", fmt(settings.workers)),
      kv("Time limit", fmt(settings.seconds) + " s"),
      kv("Token budget", fmt(settings.tokens)),
      kv("Max output", fmt(settings.output_tokens)),
      kv("Consecutive failures", settings.max_failures || "Off"),
      kv("Starts per minute", settings.starts_per_minute || "Unlimited"),
      para(
        "Change batch limits in Processing. Resuming skips previous attempts. Search and display filters do not change the selection.",
      ),
      msg,
      box(
        "flex",
        button(
          "Run local review",
          async () => {
            try {
              if (!limits.reportValidity()) throw Error("Check the batch limits in Processing.");
              await control("leads", {
                ...settings,
                generation: gen,
                live: true,
                batch: source,
                sample: n,
                mode: mode.value === "disputed" ? "challenge" : mode.value,
                disputed: mode.value === "disputed",
              });
              $("dialog").close();
            } catch (e) {
              msg.textContent = e.message;
            }
          },
          "primary",
        ),
        button("Edit limits", () => {
          $("dialog").close();
          location.hash = "activity";
        }),
      ),
    );
  }
  return { init, load };
})();
