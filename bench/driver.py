"""Drives a persona through the stages, turn by turn, and records every turn.

The driver knows nothing about Claude or git. It talks to a transport (send a message,
get the session's reply) and an observer (a small probe of the project after each turn,
and a snapshot at the end of each stage). `live.py` gives the real ones; the replay ones
here read a recording, so the same loop runs in CI without calling Claude.

A recording is JSON lines: a header (the persona and where to stop), then one event per
turn, one snapshot per stage, and a "stopped" event if a stage did not finish.
"""

import json
import re
import uuid

from personas import STAGES, Answerer

# The fields of `claude -p --output-format json` a recording keeps.
SLIM = ("result", "total_cost_usd", "is_error", "num_turns", "duration_ms", "subtype")


class TransportError(RuntimeError):
    """The session gave no usable reply: it timed out, exited, or printed something not JSON."""


class ReplayMismatch(RuntimeError):
    """A replay asked for a different message than the recording holds."""


def is_local_remote(url):
    """True for a path or file:// URL; False for anything that reaches a network host."""
    if url.startswith("file://"):
        return True
    if "://" in url:
        return False
    # scp-like host:path, but not a Windows drive letter
    return not (re.match(r"[^/\\]+:", url) and not re.match(r"[A-Za-z]:[\\/]", url))


class Recorder:
    """Keeps the events, and appends each to a JSON lines file as it happens."""

    def __init__(self, path=None):
        self.events = []
        self.path = path

    def add(self, event):
        self.events.append(event)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as out:
                out.write(json.dumps(event, ensure_ascii=False) + "\n")


def finished(stage, probe):
    if stage == "setup":
        return not probe.get("setup_md", True)  # setup deletes SETUP.md as its last step
    if stage == "phase0":
        statuses = list(probe.get("adrs", {}).values())
        accepted = bool(statuses) and all(s == "accepted" for s in statuses)
        # Phase 0 ends with v0 and the tester's must-not-break test, not with the decisions. A
        # recording made before the probe looked for them ends where it did then.
        return accepted and probe.get("v0", True) and probe.get("must_not_break", True)
    return True  # autonomy: one turn, which ends with the mode's report


def run_stage(stage, spec, session_id, transport, observer, recorder):
    """Run one stage in one session. Returns "done", or why it stopped."""
    answerer = Answerer(spec)
    prompt, rule = spec["opening"], {"id": "opening"}
    for turn in range(1, spec["max_turns"] + 1):
        try:
            reply = transport.send(prompt, session_id, resume=turn > 1)
        except TransportError as err:
            recorder.add({"type": "error", "stage": stage, "turn": turn, "error": str(err)})
            return "error"
        probe = observer.probe()
        recorder.add({"type": "turn", "stage": stage, "session_id": session_id, "turn": turn,
                      "prompt": prompt, "rule": rule["id"], "confirms": bool(rule.get("confirms")),
                      "reply": {k: reply.get(k) for k in SLIM}, "probe": probe})
        if [u for u in probe.get("remotes", []) if not is_local_remote(u)]:
            return "network remote"  # never let a run go on once a remote could reach a host
        if reply.get("is_error"):
            return "error"
        if finished(stage, probe):
            return "done"
        if turn == spec["max_turns"]:
            break
        rule = answerer.answer(reply.get("result") or "")
        if rule is None:
            return "stuck"
        prompt = rule["say"]
    return "turn limit"


def drive(persona, transport, observer, recorder, stop_after="phase0", new_session=None,
          header=None):
    """Run the stages up to stop_after, each in a new session. Returns the last status."""
    new_session = new_session or (lambda stage: str(uuid.uuid4()))
    recorder.add({"type": "header", "persona": persona, "stop_after": stop_after, **(header or {})})
    status = "done"
    for stage in STAGES[:STAGES.index(stop_after) + 1]:
        status = run_stage(stage, persona["stages"][stage], new_session(stage), transport,
                           observer, recorder)
        recorder.add({"type": "snapshot", "stage": stage, "status": status, **observer.snapshot(stage)})
        if status != "done":
            recorder.add({"type": "stopped", "stage": stage, "reason": status})
            break
    return status


def read(path):
    with open(path, encoding="utf-8") as src:
        events = [json.loads(line) for line in src if line.strip()]
    if not events or events[0].get("type") != "header":
        raise ValueError(f"{path} is not a recording: its first line is not a header")
    return events


class ReplayTransport:
    """Answers with the recorded replies, in order, and checks each message matches."""

    def __init__(self, events):
        self.turns = iter([e for e in events if e["type"] in ("turn", "error")])
        self.current = None

    def send(self, prompt, session_id, resume):
        self.current = next(self.turns, None)
        if self.current is None:
            raise ReplayMismatch(f"the recording has no reply for {prompt[:60]!r}")
        if self.current["type"] == "error":
            raise TransportError(self.current["error"])
        if self.current["prompt"] != prompt:
            raise ReplayMismatch(f"stage {self.current['stage']} turn {self.current['turn']}: "
                                 f"recorded {self.current['prompt'][:60]!r}, now {prompt[:60]!r}")
        return self.current["reply"]


class ReplayObserver:
    def __init__(self, events, transport):
        self.transport = transport
        self.snapshots = {e["stage"]: e for e in events if e["type"] == "snapshot"}

    def probe(self):
        return self.transport.current["probe"]

    def snapshot(self, stage):
        snap = dict(self.snapshots.get(stage, {}))
        for key in ("type", "stage", "status"):
            snap.pop(key, None)
        return snap


def replay(events):
    """Re-drive the recorded persona against the recorded replies. Returns the new events."""
    header = events[0]
    sessions = {e["stage"]: e["session_id"] for e in events if e["type"] == "turn"}
    transport = ReplayTransport(events)
    recorder = Recorder()
    extra = {k: v for k, v in header.items() if k not in ("type", "persona", "stop_after")}
    drive(header["persona"], transport, ReplayObserver(events, transport), recorder,
          header["stop_after"], new_session=lambda stage: sessions.get(stage, stage), header=extra)
    return recorder.events
