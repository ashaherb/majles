#!/usr/bin/env python3
"""The Majles benchmark: drive a scripted developer through a fresh project, and score it.

    python3 bench/run.py run --persona a-week-no-design --stop-after phase0
    python3 bench/run.py replay bench/fixtures/week-run.jsonl

`run` spends the maintainer's Claude usage and never creates a GitHub repo or pushes
(bench/README.md). `replay` re-drives a recording without calling Claude, and scores it.
Both exit 0 when every check that applies passes, 1 when one fails, and 3 when the run did
not finish (a stage stopped with an error or never ran).
"""

import argparse
import datetime
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

import driver
import live
import personas
import scores
import v0

HERE = pathlib.Path(__file__).resolve().parent
CHECKOUT = HERE.parent
FAILED, INCOMPLETE = 1, 3  # exit codes; 2 is argparse's, for a bad command line


def write_results(events, out):
    out.mkdir(parents=True, exist_ok=True)
    result = scores.score(events)
    (out / "scores.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "report.md").write_text(scores.report(result), encoding="utf-8")
    print(scores.report(result))
    print(f"Results in {out}")
    if not result["finished"]:
        return INCOMPLETE  # a run cut off is never a pass, whatever its scored checks say
    return FAILED if result["tally"]["fail"] else 0


def cmd_run(args):
    persona = personas.load(args.persona)
    claude = shutil.which(args.claude)
    if not claude:
        sys.exit(f"{args.claude} is not on PATH; the benchmark drives Claude Code")
    commit = subprocess.run(["git", "-C", str(CHECKOUT), "rev-parse", "HEAD"], capture_output=True,
                            text=True).stdout.strip() or "unknown"
    root = pathlib.Path(args.root or tempfile.mkdtemp(prefix="majles-bench-")).resolve()
    if args.root and root.exists() and any(root.iterdir()):
        sys.exit(f"{root} is not empty; give a new or empty folder")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = pathlib.Path(args.out or HERE / "results" / f"{stamp}-{persona['id']}").resolve()
    out.mkdir(parents=True, exist_ok=True)

    env = live.prepare(root, CHECKOUT)
    project = live.new_project(root, persona["slug"], env)
    print(f"Project {project} from {commit[:12]}; stopping after {args.stop_after}", file=sys.stderr)
    transport = live.ClaudeTransport(project, env, claude, args.turn_timeout)
    observer = live.ProjectObserver(project, env, root / "v0-home", args.v0_timeout)
    recorder = driver.Recorder(out / "recording.jsonl")
    status = driver.drive(persona, transport, observer, recorder, args.stop_after,
                          header={"checkout": commit, "started": stamp})
    print(f"Run ended: {status}. The project stays in {root} for reading; delete it when done.",
          file=sys.stderr)
    return write_results(recorder.events, out)


def cmd_replay(args):
    events = driver.read(args.recording)
    try:
        again = driver.replay(events)
    except driver.ReplayMismatch as err:
        sys.exit(f"replay diverged from the recording: {err}")
    out = pathlib.Path(args.out) if args.out else pathlib.Path(tempfile.mkdtemp(prefix="majles-replay-"))
    return write_results(again, out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="a real run: spends Claude usage, stays off GitHub")
    run.add_argument("--persona", required=True, help=f"one of: {', '.join(personas.available())}, or a path")
    run.add_argument("--stop-after", choices=personas.STAGES, default="phase0",
                     help="the last stage to run (default: phase0)")
    run.add_argument("--out", help="where the recording and scores go (default: bench/results/<time>-<persona>)")
    run.add_argument("--root", help="an empty folder for the project (default: a new temporary folder)")
    run.add_argument("--claude", default="claude", help="the Claude Code command (default: claude)")
    run.add_argument("--turn-timeout", type=int, default=5400,
                     help="seconds to wait for one turn before stopping the run (default: 5400)")
    run.add_argument("--v0-timeout", type=int, default=v0.LIMIT,
                     help=f"seconds to wait for v0's one command to answer (default: {v0.LIMIT})")
    run.set_defaults(func=cmd_run)
    rep = sub.add_parser("replay", help="dry mode: re-drive a recording without Claude, and score it")
    rep.add_argument("recording", help="a recording.jsonl from a run")
    rep.add_argument("--out", help="where the scores go (default: a new temporary folder)")
    rep.set_defaults(func=cmd_replay)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (personas.PersonaError, ValueError, RuntimeError) as err:
        sys.exit(f"error: {err}")


if __name__ == "__main__":
    sys.exit(main())
