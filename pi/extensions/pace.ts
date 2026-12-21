import { createHash } from "node:crypto";
import { writeSync } from "node:fs";

// Loaded explicitly in a fresh Pi process. Ordinary workers leave the payload alone.
export default function pace(pi) {
  const interval = Number(process.env.TRACE_REQUEST_INTERVAL_MS);
  if (!Number.isInteger(interval) || interval < 1 || interval > 60000) {
    throw new Error("Invalid request interval");
  }
  let next = 0;
  pi.on("before_provider_request", async (event) => {
    const wait = Math.max(0, Math.ceil(next - performance.now()));
    if (wait > 0) await new Promise(resolve => setTimeout(resolve, wait));
    next = performance.now() + interval;
    // Only in the paired OpenAI experiment. Eliminate Pi's random temporary
    // working directory and session cache key. Emit a digest, never the text.
    const fixed = process.env.TRACE_FIXED_SYSTEM;
    if (fixed) {
      const payload = { ...event.payload };
      delete payload.prompt_cache_key;
      const [system, user] = payload.input;
      if (payload.input.length !== 2 || !["system", "developer"].includes(system.role)
          || user.role !== "user" || !system.content.startsWith(fixed)) {
        throw new Error("Unexpected Pi input shape");
      }
      payload.input = [{ ...system, content: fixed }, user];
      const sha256 = createHash("sha256").update(JSON.stringify(payload)).digest("hex");
      writeSync(1, JSON.stringify({ type: "trace_request_hash", sha256 }) + "\n");
      return payload;
    }
  });
  pi.on("after_provider_response", (event) => {
    // Setup and CPU contention can delay the first send well past its hook.
    // Re-anchor on receipt to preserve the minimum interval between real calls.
    next = Math.max(next, performance.now() + interval);
    // Emit only controlled numeric telemetry in headless JSON mode.
    const status = event.status;
    if (!Number.isInteger(status) || status < 100 || status > 599) return;
    const retry = status === 429 ? event.headers?.["retry-after"] : "";
    let retryAfter = 0;
    if (typeof retry === "string" && /^\d{1,9}$/.test(retry)) {
      retryAfter = Number(retry);
    } else if (typeof retry === "string" && retry.endsWith(" GMT") && Number.isFinite(Date.parse(retry))) {
      retryAfter = Math.max(0, Math.ceil((Date.parse(retry) - Date.now()) / 1000));
    }
    writeSync(1, JSON.stringify({ type: "trace_response", status, retryAfter }) + "\n");
  });
}
