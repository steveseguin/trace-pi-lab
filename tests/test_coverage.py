"""Check the same Pi JSON event path with long synthetic functions and shortened tool output."""

import io
import json
from types import SimpleNamespace
from unittest.mock import patch

import pi_harness as pi
from dashboard.indexer import Index
from dashboard.jobs import Queue
from tests.project import SyntheticProject


def process(events, reply):
    end = {
        "type": "message_end",
        "message": {
            "role": "assistant",
            "stopReason": "stop",
            "content": [{"type": "text", "text": reply}],
        },
    }
    stream = io.BytesIO(b"".join((json.dumps(e) + "\n").encode() for e in [*events, end]))
    return SimpleNamespace(stdout=stream, wait=lambda: 0, poll=lambda: 0)


def call(name, args, text="", failed=False):
    return [
        {"type": "tool_execution_start", "toolName": name, "toolCallId": "test", "args": args},
        {
            "type": "tool_execution_end",
            "toolCallId": "test",
            "isError": failed,
            "result": {"content": [{"type": "text", "text": text}]},
        },
    ]


class CoverageTest(SyntheticProject):
    def review(self, length, *, partial=False, finish=True):
        file = self.index.repo / "ts-rebook-service/src/main/Long.java"
        file.write_text(
            "class Long {\nint total(int value){\n"
            + "    value += 1234;\n" * length
            + "    return value + 98765;\n}\n}\n"
        )
        index = Index(self.index.repo)
        target = next(f for f in index.functions if f["name"] == "total")
        lines = index.files[target["path"]]

        def read(start, end, failed=False):
            text = "\n".join(lines[start - 1 : end])
            if end < target["end"]:
                text += "\n\n[More lines available]"
            return call("read", {"path": target["path"], "offset": start, "limit": 9999}, text, failed)

        start, end = target["start"], target["end"]
        trace = call("grep", {"path": "/review", "pattern": "total"})
        trace += read(start, start)
        if partial:
            trace += read(start + 1, end, failed=True)
        else:
            # Two overlapping chunks in reverse order.
            trace += read(end - 2, end) + read(start + 1, end - 2)
        assessment = read(start, end) if finish else []
        responses = [process(trace, "trace"), process(assessment, '{"summary":"checked","findings":[]}')]
        queue = Queue(":memory:", index)
        self.addCleanup(queue.db.close)
        with (
            patch.object(pi, "load_key", return_value="offline-placeholder"),
            patch("dashboard.reviewer.subprocess.Popen", side_effect=responses) as run,
        ):
            queue.add(pi.DEFAULT, target["id"], 1)
            queue.running = True
            queue.work()
            prompts = [entry.args[0][-1] for entry in run.call_args_list]
        return queue.snapshot()["jobs"][0], prompts

    def test_requested_range_without_returned_lines_is_incomplete(self):
        job, prompts = self.review(1100, partial=True)
        self.assertEqual(job["state"], "failed")
        self.assertIn("Review incomplete", job["error"])
        self.assertEqual(len(prompts), 1)

    def test_full_assessment_includes_lines_beyond_old_cutoff(self):
        job, prompts = self.review(1100, finish=False)
        self.assertIn("return value + 98765;", prompts[1])
        self.assertEqual(job["state"], "done")

    def test_oversized_function_needs_fresh_reads_in_second_stage(self):
        job, prompts = self.review(3600, finish=False)
        self.assertNotIn("return value + 98765;", prompts[1])
        self.assertEqual(job["state"], "failed")
        self.assertIn("Review incomplete", job["error"])
        job, _ = self.review(3600, finish=True)
        self.assertEqual(job["state"], "done")
