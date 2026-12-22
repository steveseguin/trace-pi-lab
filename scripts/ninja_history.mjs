// Offline regression fixtures. Only execute the audited ranges of these fixed Git objects.
// Node 24+, no browser, network, npm packages or working-tree sources.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { stripTypeScriptTypes } from "node:module";
import { join } from "node:path";
import { runInNewContext } from "node:vm";

const root = process.argv[2];
assert(root, "Pass the directory containing the four Ninja Git repositories.");
process.env.TZ = "America/Toronto";
const records = [];
const vdo = "vdoninja",
  social = "social_stream",
  desktop = "ssn_app",
  deck = "ssn-streamdeck";
const client = "plugin/src/api/ssn-client.ts";

function git(repo, ...args) {
  return execFileSync("git", ["--no-replace-objects", "-C", join(root, repo), ...args], {
    encoding: "utf8",
    maxBuffer: 20_000_000,
  });
}

function evaluate(source, globals = {}) {
  return runInNewContext(source, globals, { timeout: 1000 });
}

function typescript(source, globals = {}) {
  return evaluate(stripTypeScriptTypes(source), globals);
}

// Ranges use original inclusive Git line numbers. A probe has to reproduce
// the exact bad observation AND the expected result after the fix.
async function pair(repo, fix, path, before, after, probes) {
  const parent = git(repo, "rev-parse", fix + "^").trim();
  for (const [revision, ranges] of [
    [parent, before],
    [fix, after],
  ]) {
    const lines = git(repo, "show", revision + ":" + path).split(/\r?\n/);
    const parts = ranges.map(([a, b]) => {
      assert(a > 0 && b >= a && b <= lines.length);
      return lines.slice(a - 1, b).join("\n");
    });
    for (const [cause, target, claim, bad, expected, run] of probes) {
      const fixed = revision === fix;
      const line = target[Number(fixed)];
      const observed = await run(...parts);
      assert.notEqual(bad, expected);
      assert.equal(observed, fixed ? expected : bad, cause + " on " + revision);
      assert(line >= ranges[0][0] && line <= ranges[0][1]);
      records.push({
        cause,
        repo,
        path,
        fix,
        revision,
        ranges,
        claim,
        line,
        observed,
        expected,
        status: fixed ? "rejected" : "confirmed",
        source: parts.join("\n\n") + "\n",
      });
    }
  }
}

// Additional flags were selected after scoring. Keep these probes out of
// both benchmark panels and never count them as extra target hits.
if (process.argv[3] === "--followups") {
  const leaderboardFix = "b7fbad4e1527b90f1f432a36cbf490294aa7dec1";
  for (const revision of [leaderboardFix + "^", leaderboardFix]) {
    const lines = git(social, "show", revision + ":leaderboard.html").split(/\r?\n/);
    assert.match(lines[1802], /const showRank = true;/);
    assert.match(lines[1803], /const showScore = true;/);
    records.push({ revision, case: "disabled columns", reachable: false });
  }

  const original = "3781cab0fb0009f2eb7bd106ff3d5269895c05ee";
  const correction = "c3080d6c4d70898a1e59de0f9d2db44ff6376b8b";
  const path = "plugin/src/actions/timer-dial.ts";
  const test = git(deck, "show", correction + ":" + path.replace(".ts", ".test.ts"));
  assert.match(test, /suppresses all trailing rotation events for the existing 200 ms window/);
  for (const [revision, ms, fields, start, end] of [
    [original, 28, 35, 54, 85],
    [correction + "^", 30, 38, 64, 94],
    [correction, 20, 30, 65, 95],
  ]) {
    const lines = git(deck, "show", revision + ":" + path).split(/\r?\n/);
    let now = 1000;
    const Dial = typescript(
      [lines[ms - 1], "class Dial extends Object {", ...lines.slice(fields - 1, fields + 1),
        ...lines.slice(start - 1, end), "}", "Dial"].join("\n"),
      { Date: { now: () => now }, normalizeTimerDialSettings: (x) => x },
    );
    const calls = [];
    const instance = Object.assign(new Dial(), { run: (_, cmd, seconds) => calls.push([cmd, seconds]) });
    const event = { action: { id: "dial" }, payload: { settings: { stepSeconds: 10 }, pressed: true, ticks: 1 } };
    await instance.onDialDown(event);
    await instance.onDialRotate(event);
    await instance.onDialUp(event);
    event.payload.pressed = false;
    for (const elapsed of [1, 100, 199, 201]) {
      now = 1000 + elapsed;
      await instance.onDialRotate(event);
    }
    assert.deepEqual(calls, revision === correction
      ? [["timeradd", 60], ["timeradd", 10]]
      : [["timeradd", 60], ["timeradd", 10], ["timeradd", 10], ["timeradd", 10]]);
    records.push({ revision, case: "trailing rotation", seconds: calls.reduce((n, [, v]) => n + v, 0) });
  }
} else if (process.argv[3] !== "--holdout") {
  await pair(
    social,
    "441639264c04498e7cf6dcad1dd144da764d9f1b",
    "chathistory.js",
    [[163, 166]],
    [[163, 167]],
    [
      [
        "zero",
        [164, 164],
        "Exporting numeric zero as a TSV field silently writes a blank field.",
        "",
        "0",
        (s) => evaluate(s + "\nformatTsvField(0)"),
      ],
      [
        "return",
        [164, 165],
        "A lone carriage return in a TSV field survives normalization and can split the row.",
        "a\rb",
        "a b",
        (s) => evaluate(s + "\nformatTsvField('a\\rb')"),
      ],
    ],
  );

  await pair(
    social,
    "6ee290e7f1d7f85b863023562838d7600d6ebc72",
    "sources/facebook.js",
    [[969, 983]],
    [
      [984, 999],
      [911, 924],
    ],
    [
      [
        "viewers",
        [970, 985],
        "The viewer update for the compact label 1.2K is dropped instead of reporting 1200.",
        null,
        1200,
        (s, helper = "") => {
          let count = null;
          evaluate(helper + "\n" + s, {
            viewerCount: { textContent: "1.2K" },
            chrome: {
              runtime: {
                sendMessage: (_, v) => {
                  count = v.message.meta;
                },
              },
            },
          });
          return count;
        },
      ],
    ],
  );

  await pair(
    social,
    "b7fbad4e1527b90f1f432a36cbf490294aa7dec1",
    "leaderboard.html",
    [[3064, 3094]],
    [[3064, 3093]],
    [
      [
        "identity",
        [3094, 3093],
        "The row lookup reuses Sam's score row from a different platform when another Sam enters the leaderboard.",
        true,
        false,
        (s) => {
          const item = {
            dataset: { userKey: JSON.stringify(["Sam", "twitch"]) },
            querySelector: () => ({ childNodes: [{ textContent: "Sam" }] }),
          };
          return evaluate(s + "\nmatched = listItem === old; }); }\nmatched", {
            old: item,
            layout: "bar",
            leaderboardContent: { style: {}, querySelectorAll: () => [item], querySelector: () => null },
            sortedUsers: [{ name: "Sam", type: "youtube", getBadges: () => [] }],
          });
        },
      ],
    ],
  );

  await pair(
    desktop,
    "30b66c13ceb6270f000cffe3a011f20978d8295f",
    "resources/video-restream.js",
    [[89, 109]],
    [[89, 115]],
    [
      [
        "destination",
        [106, 106],
        "URLs for the same RTMP stream with and without explicit default port 1935 receive different destination IDs.",
        false,
        true,
        (s) =>
          evaluate(
            s +
              "\n['rtmp://demo.invalid/live', 'rtmp://demo.invalid:1935/live']" +
              ".map(url => publishingUrlId(publishingUrl(url, 'sample'))).every((v,_,a) => v === a[0])",
            { URL, createHash },
          ),
      ],
    ],
  );

  await pair(
    desktop,
    "09c75ea54af5ef88020f3a4bd8c572ebf593b21d",
    "youtube.js",
    [[1303, 1324]],
    [[1303, 1326]],
    [
      [
        "schedule",
        [1306, 1308],
        "An English UTC schedule label without a zone is parsed five hours late in Toronto in January.",
        "2026-01-05T20:00:00.000Z",
        "2026-01-05T15:00:00.000Z",
        (s) =>
          evaluate(
            s +
              "\nnew Date(getLockupScheduledStartTime(['Scheduled for Jan 5, 2026 3:00 PM'])).toISOString()",
          ),
      ],
    ],
  );

  await pair(
    vdo,
    "d84bd5a96bf2d2eba0aed0acade0555095cbb95c",
    "misc/timer.html",
    [[31, 93]],
    [[37, 106]],
    [
      [
        "pause",
        [82, 95],
        "The timer counts a seven second pause as elapsed time after resuming.",
        "00:00:10",
        "00:00:03",
        (s) => {
          let now = 1000;
          const screen = {};
          const clock = {
            document: { getElementById: () => screen },
            Date: class {
              getTime() {
                return now;
              }
            },
            setInterval: (f) => {
              clock.tick = f;
              return 1;
            },
          };
          evaluate(s, clock);
          clock.buttonPress({ button: 0 });
          clock.start();
          now += 2000;
          clock.buttonPress({ button: 0 });
          now += 7000;
          clock.buttonPress({ button: 0 });
          now += 1000;
          clock.tick();
          return screen.innerHTML.slice(0, 8);
        },
      ],
    ],
  );

  await pair(
    vdo,
    "e87d5049375e9148c817295df7f462bbbd810035",
    "lib.js",
    [[10130, 10239]],
    [[10130, 10237]],
    [
      [
        "scale",
        [10232, 10232],
        "A visible text label with size 200 percent gets scaled twice, displaying a base 20 pixel font at 80 pixels.",
        "80px",
        "40px",
        (s) => {
          const label = { style: {} };
          evaluate(s + "\n}", {
            label,
            holder: { label, labelContainer: {} },
            fontsize: 20,
            session: { showlabels: true, labelsize: 200 },
            vid: { dataset: {}, labelText: "Demo" },
            animated: false,
            skipAnimation: false,
            applyLayoutTransition() {},
            escapeHtml: String,
          });
          return label.style.fontSize;
        },
      ],
    ],
  );

  await pair(
    vdo,
    "74ba97a10ac3e916b9705ae034d16a3d30d4f568",
    "webrtc.js",
    [[22092, 22105]],
    [[22092, 22123]],
    [
      [
        "channels",
        [22104, 22110],
        "An active mono Opus stream switching to stereo at the same capture origin keeps the decoder configured for mono.",
        1,
        2,
        async (s) => {
          let channels = 1;
          const file = {
            audio: {
              realTime: 0,
              decoder: {
                state: "configured",
                flush() {},
                configure(c) {
                  channels = c.numberOfChannels;
                },
              },
            },
            stream_configAudio: { codec: "opus", sampleRate: 48000, numberOfChannels: 1 },
            writer_config: {},
            channel: { readyState: "open" },
          };
          evaluate(s + "\n};", {
            file,
            UUID: "demo",
            session: { rpcs: { demo: { stats: { chunked_mode_audio: {} } } } },
          });
          await file.setupChunkedAudio({ ...file.stream_configAudio, numberOfChannels: 2 }, 0);
          return channels;
        },
      ],
    ],
  );

  await pair(
    deck,
    "859ce3378256e3203fabb08ddf86193ac0cf2ad8",
    client,
    [[234, 245]],
    [
      [237, 250],
      [359, 364],
    ],
    [
      [
        "position",
        [242, 247],
        "A command carrying only a value sends it in the target slot of the positional HTTP route. The absent target should occupy a null segment.",
        "/demo/set/5",
        "/demo/set/null/5",
        (s, helper = "") => {
          const C = typescript(helper + "\nclass Client {\n" + s + "\n}\nClient", {
            DEFAULT_API_HOST: "demo.invalid",
            normalizeHost: String,
          });
          const client = new C();
          client.settings = { sessionId: "demo" };
          return new URL(client.buildHttpUrl({ action: "set", value: 5 })).pathname;
        },
      ],
    ],
  );

  await pair(
    deck,
    "e6a60266d75e868033082ba6a51c1f679b90f25a",
    client,
    [[298, 343]],
    [[298, 354]],
    [
      [
        "relay",
        [336, 341],
        "A successful HTTP response containing the legacy delivery failure token failed resolves as success.",
        "failed",
        "rejected",
        async (s) => {
          const C = typescript("class Client {\n" + s + "\n}\nClient", {
            AbortController,
            setTimeout,
            clearTimeout,
            isRecord: () => false,
            fetch: async () => ({ ok: true, text: async () => "failed" }),
          });
          const client = Object.assign(new C(), {
            settings: { sessionId: "demo" },
            buildHttpUrl() {},
            assertCurrentConnection() {},
          });
          try {
            return await client.sendHttp({ action: "test" }, true);
          } catch (e) {
            assert.match(e.message, /API request failed: test/);
            return "rejected";
          }
        },
      ],
    ],
  );

  await pair(
    deck,
    "3781cab0fb0009f2eb7bd106ff3d5269895c05ee",
    "plugin/src/actions/timer-dial.ts",
    [[48, 62]],
    [
      [54, 94],
      [35, 36],
      [28, 28],
    ],
    [
      [
        "dial",
        [56, 78],
        "Pressing and turning the timer dial also toggles playback when it should only adjust the timer.",
        "toggletimer,timeradd",
        "timeradd",
        async (s, fields = "", constant = "") => {
          const C = typescript(
            constant + "\nclass Dial extends Object {\n" + fields + "\n" + s + "\n}\nDial",
            { normalizeTimerDialSettings: (x) => x },
          );
          const calls = [];
          const dial = Object.assign(new C(), { run: (_, name) => calls.push(name) });
          const event = {
            action: { id: "dial" },
            payload: { pressed: true, ticks: 1, settings: { stepSeconds: 10 } },
          };
          await dial.onDialDown(event);
          await dial.onDialRotate(event);
          await dial.onDialUp?.(event);
          return calls.join(",");
        },
      ],
    ],
  );
} else {
  // New mechanisms selected before any model responses on these excerpts.
  await pair(
    vdo,
    "bf89682425474e2c9a501df3cd90ab8f10c7a74f",
    "webrtc.js",
    [[17723, 17741]],
    [[17723, 17745]],
    [
      [
        "jitter",
        [17726, 17726],
        "An ordinary 3 ms capture timestamp fluctuation makes the Opus encoder flush and reset.",
        1,
        0,
        async (s) => {
          let resets = 0;
          const encoder = {
            config: { codec: "opus" },
            state: "configured",
            flush() {},
            configure() {},
            reset() {
              resets++;
            },
            encode() {},
          };
          await evaluate("(async () => {" + s + "})()", {
            encoder,
            nextAudioFrameTimestamp: 100000,
            stop: false,
            value: { timestamp: 103000, numberOfFrames: 480, sampleRate: 48000 },
            errorlog(e) {
              throw e;
            },
          });
          return resets;
        },
      ],
    ],
  );

  await pair(
    desktop,
    "68f2a20d4208c680aa4c2295437d6785561ec604",
    "state.js",
    [[871, 893]],
    [[872, 896]],
    [
      [
        "pending",
        [880, 883],
        "A late persist call before the old page reloads overwrites a freshly imported source list with stale state.",
        true,
        false,
        (s) => {
          let stored = "imported";
          const Manager = evaluate("class Manager {" + s + "}\nManager", {
            localStorage: {
              setItem(_, v) {
                stored = v;
              },
            },
          });
          const instance = Object.assign(new Manager(), {
            state: { sources: new Map([["stale", 1]]), groups: new Map() },
            persistenceBatchDepth: 0,
            settingsImportPendingReload: true,
            persistenceKey: "socialStreamState",
            saveOldFormat() {},
          });
          instance.persist();
          return stored.includes("stale");
        },
      ],
    ],
  );

  await pair(
    desktop,
    "30b66c13ceb6270f000cffe3a011f20978d8295f",
    "resources/video-restream-ui.js",
    [[60, 106]],
    [[60, 114]],
    [
      [
        "choice",
        [101, 106],
        "A single broadcast arriving after a user types a link automatically opens the discovered source, ignoring the typed choice.",
        true,
        false,
        async (s) => {
          const input = { value: "" };
          const form = { querySelector: () => input };
          let opened = false;
          const result = evaluate("(async () => {" + s + "}})()", {
            panel: { querySelector: (k) => (k === "form" ? form : {}) },
            modal: { isConnected: true },
            group: { target: "youtube" },
            stateManager: { getSources: () => [] },
            isYouTubeOwnerGroup: () => true,
            fetchYouTubeOwnerStreamsForGroup: async () => [{ videoId: "A", status: "live" }],
            getRestreamSource: (x) => x,
            openVideoRestream() {
              opened = true;
            },
            options() {},
          });
          input.value = "https://www.youtube.com/watch?v=B";
          await result;
          return opened;
        },
      ],
    ],
  );

  await pair(
    deck,
    "9f261a73d7dafc23285ee782c37bfb71f603e368",
    client,
    [[275, 300]],
    [[391, 419]],
    [
      [
        "callback",
        [287, 404],
        "A relay acknowledgement consumes a pending structured command callback before the actual response arrives.",
        "ack",
        "result",
        (s) => {
          const C = typescript("class Client {" + s + "}\nClient", {
            isRecord: (x) => !!x && typeof x === "object",
            extractCapabilities: () => null,
            clearTimeout() {},
          });
          let seen;
          const client = new C();
          client.pendingRequests = new Map([
            [
              "r",
              {
                resolve: (v) => {
                  seen = v;
                },
                accept: (v) => v?.ok === true,
              },
            ],
          ]);
          for (const result of ["ack", { ok: true }])
            client.resolveCallback({ callback: { get: "r", result } });
          return seen?.ok ? "result" : seen;
        },
      ],
    ],
  );
}

console.log(JSON.stringify(records));
