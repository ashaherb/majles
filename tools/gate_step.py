#!/usr/bin/env python3
"""Run one step of the project's checks under a time limit; a heavy step alone.

    python3 tools/gate_step.py 60 -- npm run lint
    python3 tools/gate_step.py --alone 600 -- npm test

Called from .githooks/pre-push.local, so that several agents can push at once. Quiet when the
step passes; when it fails, the last lines of its output are shown.

Every step runs in its own process group. When the step ends, runs past its limit (in
seconds) or is cancelled, what is left of that group is stopped, so nothing outlives the push.
A program that moves itself to a new session, as a daemon does, is not in the group. The step
runs without git's hook variables (GIT_DIR and the rest), or a test that calls `git init` in a
temporary folder would act on this repository.

`--alone` is for the step that uses the whole machine. It holds a lock in the git directory
that every worktree of this clone shares, waiting at most `--wait` seconds for it, so such
steps take turns. The limit starts once it has the lock. The step inherits the lock, so if
this process is killed outright, the next one still waits for the step to end. An `--alone`
inside another runs straight away, under the lock already held.

A pass is never remembered: the result can depend on installed packages, ignored files and the
environment, which no key made from the commit can see.

Exit status: the step's own, 124 when it ran out of time, 125 when the lock never came.
Windows has neither process groups nor this lock: only the step itself is stopped, and
`--alone` says that checks may overlap.
"""

import argparse
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time

try:
    import fcntl
except ImportError:
    fcntl = None

TIMED_OUT, NO_LOCK = 124, 125
WAIT = 15 * 60
INSIDE = "MAJLES_GATE_STEP"  # set for every step, so a nested run knows it is one
GRACE = 1 if INSIDE in os.environ else 3  # seconds from asking a step to stop to killing it: the outer one waits longer
SIGNALS = [getattr(signal, name) for name in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, name)]
TAIL = 40
HELD = "MAJLES_CHECK_LOCK"  # tells a nested --alone which lock its parent holds


def clean_env(**more):
    return {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, INSIDE: "1", **more}


def signal_group(pid, sig):
    """True while the group still has a process to signal."""
    try:
        os.killpg(pid, sig)
        return True
    except (ProcessLookupError, PermissionError):  # macOS refuses when only finished ones are left
        return False


def stop(process):
    """Stop everything left in the step's process group: ask first, then kill. This process is
    ending too, so from here a second signal is ignored: it would skip the kill."""
    for sig in SIGNALS:
        signal.signal(sig, signal.SIG_IGN)
    if not hasattr(os, "killpg"):
        if process.poll() is None:
            process.kill()
    elif signal_group(process.pid, signal.SIGTERM):
        deadline = time.monotonic() + GRACE
        while time.monotonic() < deadline:
            process.poll()  # reap it, or it counts as alive
            if not signal_group(process.pid, 0):
                break
            time.sleep(0.02)
        signal_group(process.pid, signal.SIGKILL)
    process.wait()


def run_limited(command, limit, say, lock=None, env=None):
    """Run the step for at most `limit` seconds, and leave nothing of it running."""
    with tempfile.TemporaryFile() as log:
        try:
            process = subprocess.Popen(command, env=env or clean_env(), stdin=subprocess.DEVNULL, stdout=log,
                                       stderr=subprocess.STDOUT, start_new_session=True,
                                       pass_fds=[lock.fileno()] if lock else [])
        except OSError as e:
            say(f"could not start {command[0]}: {e.strerror}")
            return 127
        try:
            code = process.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            code = TIMED_OUT
        finally:
            stop(process)
        if code:
            log.seek(0)
            say("\n".join(log.read().decode(errors="replace").splitlines()[-TAIL:]))
            say(f"{' '.join(command)}: " + (f"stopped after {limit:g}s" if code == TIMED_OUT else f"failed ({code})"))
        return code


def take_lock(path, wait, say):
    """An open file holding the lock, or None after `wait` seconds."""
    held = open(path, "a")
    deadline, told = time.monotonic() + wait, False
    while True:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return held
        except BlockingIOError:
            if time.monotonic() >= deadline:
                held.close()
                return None
            if not told:
                say("waiting for another check in this clone to finish")
                told = True
            time.sleep(min(0.5, max(0.01, deadline - time.monotonic())))


def lock_path():
    """Where the lock every worktree of this clone shares is, or None outside a repo."""
    try:
        r = subprocess.run(["git", "rev-parse", "--git-common-dir"], env=clean_env(), capture_output=True, text=True)
    except OSError:
        return None
    return pathlib.Path(r.stdout.strip()).resolve() / "majles-check.lock" if r.returncode == 0 else None


def run_alone(command, limit, wait, say):
    path = lock_path()
    if path is None or fcntl is None:
        say("no lock here, so checks may run at the same time")
        return run_limited(command, limit, say)
    if os.environ.get(HELD) == str(path):
        return run_limited(command, limit, say)
    held = take_lock(path, wait, say)
    if held is None:
        say(f"waited {wait:g}s for another check to finish; try again when it has")
        return NO_LOCK
    with held:
        try:
            return run_limited(command, limit, say, held, clean_env(**{HELD: str(path)}))
        finally:  # by name: closing would leave it with a daemon the step started
            fcntl.flock(held, fcntl.LOCK_UN)


def main(argv, say=None):
    say = say or (lambda line: print(line, file=sys.stderr, flush=True))
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--alone", action="store_true", help="take turns with every other --alone step in this clone")
    p.add_argument("--wait", type=float, default=WAIT, help=f"with --alone: seconds to wait (default {WAIT})")
    p.add_argument("limit", type=float, help="seconds the step may run")
    p.add_argument("command", nargs=argparse.REMAINDER, help="-- and the step to run")
    a = p.parse_args(argv)
    command = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not command:
        p.error("name the step to run, after --")
    for sig in SIGNALS:  # a cancelled push stops the step
        if signal.getsignal(sig) != signal.SIG_IGN:  # one the caller ignores, as nohup does, stays ignored
            signal.signal(sig, lambda n, _: sys.exit(128 + n))
    if a.alone:
        return run_alone(command, a.limit, a.wait, say)
    return run_limited(command, a.limit, say)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
