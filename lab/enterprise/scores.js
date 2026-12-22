"use strict";

let scoreView = "Claims";
function tokenTotal({ attempts, unmetered, tokens, manual }) {
  if (manual || (unmetered && unmetered === attempts && !tokens)) return "Unmetered";
  return fmt(tokens) + (unmetered ? " *" : "");
}
function money(value) {
  if (value == null) return "—";
  return value > 0 && value < 0.000001 ? "< $0.000001" : "$" + value.toFixed(6);
}
function fraction(n, d) {
  return box(
    "score-value",
    node("b", percent(n, d)),
    node("div", fmt(n) + " / " + fmt(d), "subtle"),
  );
}
function scorecard() {
  let rows = scoreRows();
  if (!rows.length) {
    set(
      "scores",
      empty(
        "Run an automatic review or import a score file. Historical studies are available below.",
      ),
    );
    return;
  }
  const kinds = ["Claims", "Controls", "Cost & speed", "Tokens", "Reliability", "Context limits"];
  const local = !report.sharing || ["workspace", "workers"].includes($("score-source").value);
  if (local && (report.spotCheck || report.workerScorecard?.some(m => m.checks))) kinds.push("Second reviews");
  if (!kinds.includes(scoreView)) scoreView = "Claims";
  const tabs = box(
    "flex score-tabs",
    ...kinds.map((k) => {
      const b = button(k, () => {
        scoreView = k;
        scorecard();
      });
      b.setAttribute("aria-pressed", k === scoreView);
      return b;
    }),
  );
  const names = (m) =>
    box(
      "",
      node("b", modelName(m)),
      node(
        "div",
        m.provider +
          " · " +
          fmt(m.inventories) +
          (m.inventories === 1 ? " inventory" : " inventories"),
        "subtle",
      ),
    );
  let head, fields, help;
  if (scoreView === "Second reviews") {
    rows = report.workerScorecard.filter((m) => m.checks);
    head = ["Calls", "Supports", "Disputes", "Uncertain", "Incomplete", "False support", "False rejection"];
    fields = (m) => [
      fmt(m.checks), fmt(m.checkSupports), fmt(m.checkRejects), fmt(m.checkUncertain),
      fmt(m.checkIncomplete),
      fraction(m.supportedDismissed, m.supportedDismissed + m.supportedConfirmed),
      fraction(m.rejectedConfirmed, m.rejectedConfirmed + m.rejectedDismissed),
    ];
    help =
      "Per checker and worker. Votes count individual claims. Incomplete counts calls without a usable vote. False support measures how often an operator dismissed a claim the checker backed. False rejection measures how often an operator confirmed a claim the checker disputed. Both use decided claims only. Checks never change decisions.";
  } else if (scoreView === "Claims") {
    head = ["Answered", "Claims", "Open", "Confirmed", "Dismissed", "Checks"];
    fields = (m) => [
      fraction(m.answered, m.reviewAttempts),
      fmt(m.candidates),
      fmt(m.open),
      fraction(m.confirmed, m.decided),
      fraction(m.dismissed, m.decided),
      fmt(m.checks),
    ];
    help =
      "Answered covers clean or flagged reviews per attempt, including retries. Confirmation and dismissal rates use decided claims only. An open claim or a model check carries no vote.";
  } else if (scoreView === "Controls") {
    head = ["False positives", "Flagged faulty", "Missed faulty", "Uncertain"];
    fields = (m) => [
      fraction(m.falsePositives, m.controls),
      fraction(m.flaggedFaults, m.faults),
      fmt(m.faults - m.flaggedFaults),
      fmt(m.abstentions),
    ];
    help =
      "In assignment details, add an independent label to a source packet. False positives are flags on verified clean packets. Flagged faulty counts any flag on a known faulty packet. Check the individual claim to verify the cause. Uncertain answers appear separately and are excluded from both rates.";
  } else if (scoreView === "Cost & speed") {
    head = [
      "Attempts",
      "Tokens",
      "Tokens / answer",
      "Est. USD",
      "Priced",
      "Mean time",
      "Output / s",
    ];
    fields = (m) => [
      fmt(m.attempts),
      tokenTotal(m),
      m.tokensPerAnswer == null ? "—" : fmt(Math.round(m.tokensPerAnswer)),
      money(m.estimatedUsd) + (m.priced && m.priced < m.attempts ? " *" : ""),
      fmt(m.priced) + " / " + fmt(m.attempts),
      m.meanSeconds == null ? "—" : fmt(m.meanSeconds) + " s",
      m.outputTokensPerSecond == null ? "—" : m.outputTokensPerSecond.toFixed(1),
    ];
    help =
      "Includes checks and retries. Time covers the whole worker attempt. Output tokens per second include reasoning and startup time. Estimates use OpenAI standard text rates with 30-minute writes, as recorded or dated " +
      report.pricingAsOf +
      " for older usage. A star marks partial totals. Missing prices appear as a dash.";
  } else if (scoreView === "Tokens") {
    head = ["Total", "Input", "Cache read", "Cache write", "Output", "Reasoning", "Unmetered"];
    fields = (m) => [
      tokenTotal(m),
      ...[
        m.inputTokens,
        m.cached,
        m.cacheWriteTokens,
        m.outputTokens,
        m.reasoningTokens,
        m.unmetered,
      ].map(fmt),
    ];
    help =
      "Only reported usage contributes. A star marks a partial total. Reasoning is part of output. Cache reads and writes are separate from fresh input.";
  } else if (scoreView === "Reliability") {
    head = [
      "Reviews",
      "Uncertain",
      "Unfinished",
      "Timeouts",
      "Rate / quota",
      "Invalid",
      "Context stops",
    ];
    fields = (m) =>
      [
        m.reviewAttempts,
        m.uncertain,
        m.unfinished,
        m.timeouts,
        m.rateLimits,
        m.invalidReplies,
        m.contextStops,
      ].map(fmt);
    help =
      "Unfinished reviews include interrupted, pending retry and in-flight attempts. The last four columns show known causes. Uncertain replies and reviewer checks are excluded from unfinished counts.";
  } else {
    head = [
      "Measured",
      "Limit hits",
      "Compactions",
      "Short packets",
      "Failures",
      "Summary tokens",
      "Output limits",
    ];
    fields = (m) => [
      fmt(m.contextMeasured) + " / " + fmt(m.attempts),
      fmt(m.contextLimitHits),
      fmt(m.compactions),
      fmt(m.compactPackets),
      fmt(m.compactionFailures),
      fmt(m.compactionTokens),
      fmt(m.outputLimits),
    ];
    help =
      "Limit hits include recovered overflows. Compactions include shortened system instructions and Pi summaries. Preflight shortening can prevent a hit. Measured counts attempts with context telemetry. Older attempts have no context history.";
  }
  const results = table(
    ["Model", ...head],
    rows.map((m) => [names(m), ...fields(m)]),
  );
  for (const cell of results.querySelectorAll("td:not(:first-child)"))
    cell.dataset.label = head[cell.cellIndex - 1];
  const parts = [tabs];
  if (scoreView === "Second reviews" && report.spotCheck) {
    const q = report.spotCheck;
    parts.push(box(
      q.unmeteredToday ? "notice warn" : "notice",
      node("b", "Local spot checks · " + (q.unmeteredToday ? "Paused until midnight UTC due to missing usage" :
        q.today >= q.dailyLimit ? "Daily limit reached" :
        q.available ? fmt(q.available) + (q.available === 1 ? " slot available" : " slots available") :
        fmt((q.sourceChecks + 1) * q.regionsPerCheck - q.reviewedRegions) + " more regions needed")),
      para("Regions reviewed on this inventory · " + fmt(q.reviewedRegions) +
        "  /  Source checks · " + fmt(q.sourceChecks) + "  /  Spot checks today (UTC) · " + fmt(q.today) + " of " + q.dailyLimit),
      para("One slot per " + q.regionsPerCheck + " distinct regions. Only open P1 claims or P2 claims flagged on the same line by multiple passes qualify. Preview the queue before sending a single claim (up to " +
        fmt(q.maxRequestBytes) + " bytes)."),
      node("code", "./trace spot-check"),
    ));
  }
  if (rows.length) parts.push(results, para(help));
  else parts.push(para("No second reviews recorded in this workspace yet."));
  set("scores", ...parts);
}

function renderArchive() {
  if ($("archive").childElementCount) return;
  const ref = report.reference;
  function study(title, ...children) {
    const details = node("details");
    details.append(node("summary", title), ...children);
    return details;
  }

  set(
    "archive",
    study(
      "Connected reviews · Nemotron and Luna",
      table(
        ["Model", "Stage", "Targets found", "Exact", "Controls flagged", "Total tokens"],
        ref.connected.flatMap((r) => [
          [r.model, "Review", r.targets + "/16", r.exact + "/16", r.alerts + "/16", fmt(r.tokens)],
          [
            r.model,
            "After checks",
            r.checkedTargets + "/16",
            r.checkedExact + "/16",
            r.checkedAlerts + "/16",
            fmt(r.tokens + r.checkTokens),
          ],
        ]),
      ),
      para(
        "Each model reviewed 16 faulty transactions and 16 working controls. Exact credit required both runtime outcomes. Totals after checks include the first review. Do not add the rows together.",
      ),
      node("code", ref.connectedSource),
    ),
    study(
      "GLM Flash · four idle timeouts",
      table(
        ["Model", "Study", "Idle limits", "Usage"],
        ref.interruptions.map((r) => [
          r.model,
          r.study,
          r.idleSeconds.join(" s, ") + " s",
          "Unknown",
        ]),
      ),
      para(
        "None of these attempts returned a scored answer or token meter. They earn no accuracy or cost estimate.",
      ),
      ...ref.interruptions.map((r) => node("div", r.source, "subtle")),
    ),
    study(
      ref.title,
      table(
        ["Model", "Setting", "Detected", "Controls cleared", "Tokens", "Median"],
        ref.rows.map((r) => [
          r.model,
          r.setting,
          r.hits + "/4",
          r.controls + "/4",
          fmt(r.tokens),
          r.medianSeconds + " s",
        ]),
      ),
      para(ref.note),
      node("code", ref.source),
    ),
  );
  if (ref.nvidia) {
    const results = (rows) => {
      const headings = ["Model", "Calls", "Exact bugs", "Clean", "False flags", "Tokens", "Median", "Failures"];
      const block = table(headings, rows.map((r) => [
        r.model,
        fmt(r.attempts),
        r.faultVotes ? r.exact + " / " + r.faultVotes : "—",
        r.controlVotes ? r.cleared + " / " + r.controlVotes : "—",
        r.controlVotes ? fmt(r.falseAlarms) : "—",
        r.unmetered === r.attempts ? "Unknown" : fmt(r.tokens) + (r.unmetered ? " *" : ""),
        fmt(r.medianSeconds) + " s",
        Object.entries(r.failures).map(([key, n]) => fmt(n) + " × " + key).join(", ") || "—",
      ]));
      block.classList.add("nvidia-results");
      for (const cell of block.querySelectorAll("td:not(:first-child)"))
        cell.dataset.label = headings[cell.cellIndex];
      return block;
    };
    $("archive").append(study(
      "NVIDIA Build · 15 chat models on generated bugs",
      para("Inkling 2 Mini found all four bugs and cleared all four controls. In a separate run through the full review queue, it found 11 of 12 seeded bugs, cleared 11 working files and abstained on one. One extra claim on a faulty file was unsupported."),
      para("Four faulty and four working cases per model. Exact credit requires the failing input and both outputs. Fractions cover decisive answers only. Missing usage or two incomplete answers stopped that model early. A star marks partial tokens. Median time includes failures."),
      results(ref.nvidia.screen.models),
      node("h3", "Follow-up with thinking disabled by request"),
      results(ref.nvidia.thinkingOff.models),
      para("One short screening run per setting. These results measure this endpoint and token budget. Confirm on independent examples before changing your review model."),
      node("code", "results/nvidia-study/summary.json"),
    ));
  }
}

function scoreRows() {
  const sharing = report.sharing;
  $("sharing-actions").hidden = $("score-selector").hidden = !sharing;
  if (!sharing) return report.scorecard;
  const { peers, combined, issues } = sharing;
  const select = $("score-source");
  const split = report.workerScorecard?.some(m => m.worker === "direct");
  const last = select.value || (split ? "workers" : report.scorecard.length || !peers.length ? "workspace" : "all");
  const count = peers.length + Number(report.scorecard.length > 0);
  const choices = [
    ["This workspace", "workspace"],
    ...(split ? [["This workspace · by worker", "workers"]] : []),
    ["All sources (" + count + ")", "all"],
    ...peers.map((p) => [
      cap(p.location) + " · " + p.source.slice(0, 10) + " · v" + p.revision,
      p.source,
    ]),
  ];
  const key = JSON.stringify(choices);
  if (select.dataset.options !== key) {
    set("score-source", ...choices.map(([text, id]) => new Option(text, id)));
    select.dataset.options = key;
    select.value = choices.some(([, v]) => v === last) ? last : "workspace";
  }
  const other = peers.find((p) => p.source === select.value);
  const rows = other ? other.scorecard : select.value === "all" ? combined
    : select.value === "workers" ? report.workerScorecard : report.scorecard;
  const attempts = rows.reduce((total, r) => total + r.attempts, 0);
  const tokens = rows.reduce((total, r) => total + r.tokens, 0);
  const unmetered = rows.reduce((total, r) => total + r.unmetered, 0);
  const priced = rows.reduce((total, r) => total + r.priced, 0);
  const cost = rows.reduce((total, r) => total + (r.estimatedUsd || 0), 0);
  set(
    "score-scope",
    fmt(attempts) +
      " attempts · " +
      (attempts && unmetered === attempts && !tokens
        ? "Usage unmetered"
        : fmt(tokens) +
          " reported tokens" +
          (unmetered ? " · " + fmt(unmetered) + " unmetered" : "")) +
      (priced
        ? " · Est. " +
          money(cost) +
          (priced < attempts ? " for " + fmt(priced) + " priced attempts" : "")
        : "") +
      (other ? " · updated " + other.updated : ""),
  );
  $("share-scores").disabled = !report.scorecard.length;
  $("manage-sources").textContent = "Sources (" + count + ")";
  set(
    "score-warning",
    ...issues.map((m) => para(m)),
    ...(sharing.changed
      ? [para("Workspace scores differ from the checkout. Use Share scores to review the update.")]
      : []),
  );
  return rows;
}

function snapshotPreview(doc) {
  const raw = node("details");
  raw.append(node("summary", "Inspect shared JSON"), node("pre", JSON.stringify(doc, null, 2)));
  return box(
    "share-preview",
    kv("Source", doc.source),
    kv("Revision", doc.revision + " · " + doc.updated),
    table(
      ["Profile", "Attempts", "Claims", "Tokens"],
      doc.rows.map((m) => [modelName(m), fmt(m.attempts), fmt(m.candidates), tokenTotal(m)]),
    ),
    raw,
  );
}

function scoreAction(name, fn) {
  const b = button(
    name,
    async () => {
      b.disabled = true;
      try {
        await fn();
      } catch (error) {
        modal("Score update failed", para(error.message));
      } finally {
        b.disabled = false;
      }
    },
    "primary",
  );
  return b;
}

async function shareScores() {
  const doc = await api("scores/export", {});
  modal(
    "Share workspace scores",
    para(
      "Only these model IDs and aggregate measurements will be shared. Check model names for private information. Source, prompts, claims, notes and imported scores stay local.",
    ),
    snapshotPreview(doc),
    para(
      "Use Download scores for a private transfer. Save to checkout writes a local file. Pushing that file to the public repository shares model IDs and measurements with everyone.",
    ),
    box(
      "flex",
      button("Download scores", () => download(doc, "scores-" + doc.source)),
      scoreAction("Save to checkout", async () => {
        await api("scores/publish", doc);
        modal(
          "Saved to checkout",
          node("code", "results/scorecards/" + doc.source + ".json"),
          para(
            "This file is local. Only commit it if the model IDs and measurements are approved for publication.",
          ),
        );
        await refresh();
      }),
    ),
  );
}

async function importScores(file) {
  if (file.size > 1000000) throw new Error("Use a score file up to 1 MB.");
  const text = await file.text();
  const { snapshot: doc, action } = await api("scores/preview", { text });
  const parts = [snapshotPreview(doc)];
  if (action === "unchanged") {
    parts.push(para("This revision is already imported. Totals are unchanged."));
  } else {
    parts.push(
      para(
        "Import only from a trusted sender. This affects the combined scorecard. Local claims, files and coverage stay unchanged.",
      ),
      scoreAction(
        action === "replace" ? "Replace previous scores" : "Import this snapshot",
        async () => {
          await api("scores/import", { text });
          $("dialog").close();
          $("score-source").value = "all";
          await refresh();
        },
      ),
    );
  }
  modal("Review score import", ...parts);
}

function manageSources() {
  const s = report.sharing;
  const me = box(
    "",
    node("b", "This workspace"),
    node("div", s.source, "subtle"),
    para(
      s.published
        ? "Checkout copy v" + s.published + " is excluded. This workspace supplies live scores."
        : "This workspace supplies live scores.",
    ),
  );
  const peers = s.peers.map((p) =>
    kv(
      cap(p.location) + " · " + p.source.slice(0, 10),
      "v" +
        p.revision +
        " · " +
        p.updated +
        " · " +
        p.scorecard.map((m) => modelName(m)).join(", "),
    ),
  );
  const controls = s.imports.map((source) =>
    button("Remove import " + source.slice(0, 10), () => {
      modal(
        "Remove imported scores?",
        node("code", source),
        para("This removes the local import. A file in the checkout still contributes if present."),
        scoreAction("Remove import", async () => {
          await api("scores/forget", { source });
          $("dialog").close();
          await refresh();
        }),
      );
    }),
  );
  modal(
    "Score sources",
    me,
    ...peers,
    para(
      "One latest revision per source. Checkout files are read from results/scorecards. Imported scores stay in this database. Manual answers and historical benchmarks are separate.",
    ),
    box("flex", ...controls),
  );
}

function initScores() {
  $("score-source").onchange = scorecard;
  $("share-scores").onclick = wrap(shareScores);
  $("manage-sources").onclick = wrap(manageSources);
  const f = $("score-file");
  $("import-scores").onclick = () => f.click();
  f.onchange = wrap(async () => {
    const file = f.files[0];
    f.value = "";
    if (file) await importScores(file);
  });
}
