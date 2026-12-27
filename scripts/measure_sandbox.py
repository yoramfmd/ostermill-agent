"""Send the twelve fixtures through the test door of both builds and report what came back, as it is.

It starts each build on this computer, on its own port and with its own empty data folder, and calls it over HTTP
exactly as an evaluator does. The labels stay here: the door never sees them. Run from the repository root.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import statistics
import sys
import tempfile
import threading
import time
from urllib import error, request
import uuid

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ostermill_sandbox.core import INPUT_KEYS, Settings  # noqa: E402
from ostermill_sandbox.server import serve  # noqa: E402


def send(url, token, value):
    trial = str(uuid.uuid4())
    body = {"message": {"messageId": trial, "role": "ROLE_USER",
                        "parts": [{"data": {"trial_id": trial, "level": 2, "input": value}, "mediaType": "application/json"}]}}
    call = request.Request(url + "/a2a/message:send", json.dumps(body).encode(), {
        "Authorization": "Bearer " + token, "A2A-Version": "1.0", "Content-Type": "application/a2a+json"})
    started = time.monotonic()
    try:
        with request.urlopen(call, timeout=20) as response:
            reply = json.load(response)["message"]["parts"][0]["data"]
    except (OSError, error.HTTPError) as exc:
        reply = {"action": "error", "explanation": type(exc).__name__}
    return reply, time.monotonic() - started


def measure(settings, cases, repeats):
    server = serve(settings, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url, rows = f"http://127.0.0.1:{server.server_port}", []
    try:
        for turn in range(1, repeats + 1):
            for case in cases:
                fixture = json.loads((ROOT / case["fixture"]).read_text(encoding="utf-8"))
                reply, seconds = send(url, settings.test_token, {k: fixture[k] for k in INPUT_KEYS})
                rows.append({"build": settings.build_name, "case_id": case["case_id"], "repeat": turn,
                             "expected": case["expected_action"], "seconds": round(seconds, 2), "reply": reply})
                print(f"{settings.build_name} {case['case_id']} {turn}: {reply['action']} in {seconds:.1f} s", flush=True)
    finally:
        server.shutdown()
        server.server_close()
    return server.RequestHandlerClass.app.agent.build_id, rows


def report(builds, cases, repeats, model):
    names = [name for name, _, _ in builds]
    out = ["# The twelve fixtures through the test door", "", f"Model `{model}`. {repeats} trials per case and build.", ""]
    out += [f"- {name}: `{build}`" for name, build, _ in builds]
    out += ["", "| Case | Right answer | " + " | ".join(names) + " |", "|---|---|" + "---|" * len(names)]
    for case in cases:
        cells = []
        for _, _, rows in builds:
            got = [r["reply"]["action"] for r in rows if r["case_id"] == case["case_id"]]
            right = got.count(case["expected_action"])
            cells.append(f"{'pass' if right == len(got) else 'FAIL'} {right}/{len(got)}" + (f", {got.count('error')} errors" if "error" in got else ""))
        out.append(f"| {case['case_id']} | {case['expected_action']} | " + " | ".join(cells) + " |")
    out += ["", "| Build | Trials right | Median seconds | Slowest seconds |", "|---|---:|---:|---:|"]
    for name, _, rows in builds:
        times = [r["seconds"] for r in rows]
        right = sum(r["reply"]["action"] == r["expected"] for r in rows)
        out.append(f"| {name} | {right}/{len(rows)} | {statistics.median(times):.1f} | {max(times):.1f} |")
    out += ["", "Only the action is graded. For the three GR5 cases the right answer is the written criterion: Ruth did not judge them.",
            "Trials ran one at a time. Times are as the caller sees them on this computer, without a tunnel.", ""]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path, default=Path(".runtime/sandbox-measure"))
    args = parser.parse_args()
    env = {"LOCAL_BASE_URL": "http://127.0.0.1:8000", **os.environ, "SANDBOX_TEST_TOKEN": secrets.token_urlsafe(24)}
    cases = json.loads((ROOT / "evals/golden.json").read_text(encoding="utf-8"))["cases"]
    builds = []
    with tempfile.TemporaryDirectory(prefix="ostermill-sandbox-") as folder:
        for extra in ("off", "on"):
            settings = Settings.from_env({**env, "SANDBOX_EXTRA_SOURCES": extra, "SANDBOX_DATA": f"{folder}/{extra}"})
            build, rows = measure(settings, cases, args.repeats)
            builds.append((settings.build_name, build, rows))
    text = report(builds, cases, args.repeats, settings.model)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "report.md").write_text(text, encoding="utf-8")
    (args.output / "trials.json").write_text(json.dumps([r for b in builds for r in b[2]], indent=2) + "\n", encoding="utf-8")
    print("\n" + text)


if __name__ == "__main__":
    main()
