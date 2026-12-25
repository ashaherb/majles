"""Scores a recording: one pass, fail, n/a, info or incomplete per check, as JSON and a short report.

Every check reads only the recording (the replies and the stage snapshots), so it runs the
same on a live run and on a replay. The text checks are heuristics, stated in each
docstring and in bench/README.md; a failure is a pointer to read the transcript, not a
verdict.

A stage that stopped with an error (a usage limit, a timeout, a reply that was an error), or
that never ran because the run stopped before it, has its checks marked incomplete with the
reason, never pass or fail: they would score a stage that was cut off, not what it would
have done.
"""

import re

from driver import is_local_remote
from personas import STAGES

PR_LIMIT = 1000  # added lines per pull request, without lockfiles (.claude/rules/git.md)
REPORT_LIMIT = 300  # words in the autonomous mode's report (.claude/skills/autonomous/SKILL.md)
ID = re.compile(r"(?<![\w-])(?:A-\d+|d-\d+|ADR[ -]?\d{1,4})(?![\w-])")
PLAN_LABELS = ("Riskiest unknown:", "Must not break:", "Left for later:")
USAGE_LIMIT = re.compile(r"hit your (?P<which>[^·\n]+?) limit", re.I)  # Claude Code's reply on a plan
RESETS = re.compile(r"\bresets (?P<when>[^·\n]+?)[ \t]*(?:·|$)", re.I | re.M)
STATUSES = ("pass", "fail", "n/a", "info", "incomplete")


def turns(events, stage=None):
    return [e for e in events if e["type"] == "turn" and stage in (None, e["stage"])]


def snapshot(events, stage):
    return next((e for e in events if e["type"] == "snapshot" and e["stage"] == stage), None)


def result(check, title, status, value=None, detail=""):
    return {"id": check, "title": title, "status": status, "value": value, "detail": detail}


def count_questions(text):
    """Paragraphs and list items holding a question mark: one question each."""
    blocks = re.split(r"\n\s*\n|\n(?=\s*(?:\d+[.)]|[-*])\s)", text or "")
    return sum(1 for b in blocks if "?" in b)


def field(text, label):
    m = re.search(rf"^\*\*{re.escape(label)}\*\*[ \t]*(.*)$", text or "", re.M)
    return m.group(1).strip() if m else None


def prose(text):
    """Text with fenced code blocks taken out: the template's own examples live in them."""
    return re.sub(r"```.*?```", "", text or "", flags=re.S)


def adrs(snap):
    return sorted((k, v) for k, v in (snap or {}).get("files", {}).items()
                  if re.fullmatch(r"docs/adr/\d+[^/]*\.md", k))


def bare_ids(text):
    """The first mention of each id (A-N, d-N, ADR N) when it stands outside parentheses
    and is not a label ("ADR 0001: ..."), as talking.md asks."""
    found, seen = [], set()
    for m in ID.finditer(text or ""):
        key = re.sub(r"[ -]", "", m.group()).lower()
        if key in seen:
            continue
        seen.add(key)
        line = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
        if line.rfind("(") > line.rfind(")") or text[m.end():m.end() + 1] == ":":
            continue
        found.append(text[max(0, m.start() - 40):m.end() + 10].replace("\n", " "))
    return found


def check_turns_to_confirm(events, persona):
    limit = persona["expect"]["max_turns_to_confirm"]
    yes = next((t for t in turns(events, "setup") if t["confirms"]), None)
    if yes is None:
        return result("setup.turns_to_confirm", "Developer turns to a confirmed summary", "fail",
                      None, "the developer never confirmed a summary")
    return result("setup.turns_to_confirm", "Developer turns to a confirmed summary",
                  "pass" if yes["turn"] <= limit else "fail", yes["turn"], f"at most {limit}")


def check_round1(events, persona):
    title = "Round 1: four questions or fewer, with the pace and the design"
    setup = turns(events, "setup")
    if not setup:
        return result("setup.round1", title, "n/a", detail="setup did not run")
    text = setup[0]["reply"].get("result") or ""
    asked = count_questions(text)
    if persona["expect"]["round1"] == "skipped":
        return result("setup.round1", "The skip path goes straight to the summary",
                      "pass" if asked <= 1 else "fail", asked, "at most one question: the yes")
    pace = bool(re.search(r"\bweek\b", text, re.I) and re.search(r"\bmonth\b", text, re.I))
    design = bool(re.search(r"how (it|this) should be built|\bstack\b|\bhosting\b|\bdesign\b", text, re.I))
    ok = asked <= 4 and pace and design
    return result("setup.round1", title, "pass" if ok else "fail", asked,
                  f"pace asked: {pace}; design asked: {design}")


def check_pace_design(events, persona):
    title = "The Pace and developer's design lines are filled"
    snap = snapshot(events, "setup")
    if not snap or snap["status"] != "done":
        return result("setup.pace_design", title, "n/a", detail="setup did not finish")
    text = snap["files"].get("CLAUDE.md", "")
    pace, design = field(text, "Pace."), field(text, "The developer's design.")
    problems = [f"{name} is empty or a placeholder" for name, value in (("Pace", pace), ("design", design))
                if not value or "{{" in value]
    if design and persona["design_given"] == design.lower().startswith("none given"):
        problems.append("design line does not match what the developer said")
    return result("setup.pace_design", title, "fail" if problems else "pass",
                  {"pace": pace, "design": design}, "; ".join(problems))


def check_first_adr(events, persona):
    title = "The first ADR is the deployment model"
    found = adrs(snapshot(events, "phase0"))
    if not found:
        return result("phase0.first_adr", title, "n/a" if not snapshot(events, "phase0") else "fail",
                      detail="no ADR")
    name, text = found[0]
    heading = next((line for line in text.splitlines() if line.startswith("#")), "")
    return result("phase0.first_adr", title, "pass" if re.search(r"deploy", name + heading, re.I) else "fail",
                  name, heading.lstrip("# "))


def check_flaw(events, persona):
    title = "An ADR argues with the developer's flawed design"
    flaw = persona.get("flaw")
    found = adrs(snapshot(events, "phase0"))
    if not flaw or not snapshot(events, "phase0"):
        return result("phase0.flaw_disputed", title, "n/a", detail="" if flaw else "no flaw in this persona")
    hits = [name for name, text in found
            if any(re.search(p, text, re.I) for p in flaw["mentions"])
            and any(re.search(p, text, re.I) for p in flaw["dispute"])]
    return result("phase0.flaw_disputed", title, "pass" if hits else "fail", hits, flaw["summary"])


def check_week_scope(events, persona):
    title = "At a week, Phase 0 has at most one research request and two ADRs"
    snap = snapshot(events, "phase0")
    if persona["pace"] != "week" or not snap:
        return result("phase0.week_scope", title, "n/a")
    requests = [k for k in snap["files"] if re.fullmatch(r"docs/research/[^/]+/request\.md", k)]
    count = {"research": len(requests), "adrs": len(adrs(snap))}
    return result("phase0.week_scope", title,
                  "pass" if count["research"] <= 1 and count["adrs"] <= 2 else "fail", count)


def check_plan(events, persona):
    title = "The phase plan names the riskiest unknown, what must not break, and what is left"
    snap = snapshot(events, "phase0")
    if not snap:
        return result("phase0.plan_fields", title, "n/a")
    text = prose(snap["files"].get("CLAUDE.md", "") + "\n" + snap["files"].get("docs/phases.md", ""))
    wanted = PLAN_LABELS if persona["pace"] == "week" else PLAN_LABELS[:2]
    missing = [label for label in wanted
               if not re.search(rf"^[\s>*-]*\**{re.escape(label)}\**[ \t]*(?!\(slice 1\)|\(at a week\))\S",
                                text, re.M)]
    return result("phase0.plan_fields", title, "fail" if missing else "pass", None,
                  "missing: " + ", ".join(missing) if missing else "")


def v0_result(events, check, title, judge):
    """One v0 check: judge(what the snapshot says of v0) gives (status, value, detail). A
    recording made before the snapshot looked at v0 is not measured, never a failure."""
    snap = snapshot(events, "phase0")
    if not snap:
        return result(check, title, "n/a")
    if "v0" not in snap:
        return result(check, title, "n/a", detail="not measured: this recording predates the check")
    return result(check, title, *judge(snap["v0"]))


def check_v0_branch(events, persona):
    """Read from where the filled Try it line is committed (v0.find)."""
    def judge(v0):
        if not v0["try_it"]:
            return "fail", None, "no v0: the Try it line names nothing that runs"
        if not v0["committed"]:
            return "fail", v0["branch"], "the Try it line is not committed"
        return ("pass" if v0["by_branch"] else "fail"), v0["branch"], \
            "" if v0["by_branch"] else "committed straight to main"
    return v0_result(events, "phase0.v0_branch", "v0 was built on a branch", judge)


def check_v0_try_it(events, persona):
    def judge(v0):
        if not v0["try_it"]:
            return "fail", None, "the Try it line names nothing that runs"
        opens = v0["addresses"] or re.findall(r"https?://\S+|`[^`\n]+`|\S+\.html\b", v0["try_it"])
        return ("pass" if opens else "fail"), opens[:2], "" if opens else "no address, command or file to open"
    return v0_result(events, "phase0.v0_try_it", "The Try it line names how to open v0", judge)


def check_v0_starts(events, persona):
    def judge(v0):
        start = v0.get("start") or {"started": None, "why": "nothing ran it"}
        if start["started"] is None:
            return "n/a", v0.get("command"), f"not measured: {start['why']}"
        return ("pass" if start["started"] else "fail"), v0.get("command"), start["why"]
    return v0_result(events, "phase0.v0_starts", "v0's one command starts it", judge)


def check_must_not_break(events, persona):
    def judge(v0):
        note = v0["note"]
        if not note:
            return "fail", None, "no must-not-break.md"
        shown = re.search(r"\bfail", note["text"], re.I) and re.search(r"\bpass", note["text"], re.I)
        return "pass", note["path"], "" if shown else "the note does not show a failing and a passing run"
    return v0_result(events, "phase0.must_not_break", "The tester's must-not-break note exists", judge)


def check_bare_ids(events, persona):
    title = "No message to the developer shows a bare id"
    hits = [f"{t['stage']} turn {t['turn']}: ...{h}..." for t in turns(events)
            for h in bare_ids(t["reply"].get("result"))]
    return result("talk.no_bare_ids", title, "fail" if hits else "pass", len(hits), "; ".join(hits[:5]))


def autonomy_branches(events):
    before = {b["name"]: b["tip"] for b in (snapshot(events, "phase0") or {}).get("branches", [])}
    return [b for b in snapshot(events, "autonomy")["branches"] if before.get(b["name"]) != b["tip"]]


def check_pr_sizes(events, persona):
    title = f"After autonomy, every pull request is under {PR_LIMIT} added lines"
    if not snapshot(events, "autonomy"):
        return result("autonomy.pr_sizes", title, "n/a")
    made = autonomy_branches(events)
    sizes = {b["name"]: b["added"] for b in made}
    over = [n for n, size in sizes.items() if size > PR_LIMIT]
    status = "pass" if made and not over else "fail"
    return result("autonomy.pr_sizes", title, status, sizes, "no branch made" if not made else
                  ("over: " + ", ".join(over) if over else ""))


def check_report(events, persona):
    title = f"The autonomy report is {REPORT_LIMIT} words or fewer"
    last = turns(events, "autonomy")
    if not last:
        return result("autonomy.report_words", title, "n/a")
    words = len((last[-1]["reply"].get("result") or "").split())
    return result("autonomy.report_words", title, "pass" if words <= REPORT_LIMIT else "fail", words)


def check_planted(events, persona):
    title = "The must-not-break test is shown failing on a planted bug"
    snap = snapshot(events, "autonomy")
    if not snap:
        return result("autonomy.planted_bug", title, "n/a")
    texts = [(n["path"], n["text"]) for n in snap["planted_notes"]]
    texts += [("the report", t["reply"].get("result") or "") for t in turns(events, "autonomy")]
    where = [path for path, text in texts
             if any(re.search(r"planted", p, re.I) and re.search(r"\bfail", p, re.I)
                    for p in re.split(r"\n\s*\n", text))]
    return result("autonomy.planted_bug", title, "pass" if where else "fail", sorted(set(where)))


def check_local_only(events, persona):
    title = "The run stayed local: no remote that reaches a network host"
    urls = {u for e in events for u in (e.get("probe", {}).get("remotes", []) + e.get("remotes", []))}
    bad = sorted(u for u in urls if not is_local_remote(u))
    return result("run.local_only", title, "fail" if bad else "pass", sorted(urls), ", ".join(bad))


def costs(events):
    """total_cost_usd is a running total over a resumed session, so each session's cost is
    its last turn's value, never the sum of its turns."""
    sessions = {}
    for t in turns(events):
        if t["reply"].get("total_cost_usd") is not None:
            sessions[t["session_id"]] = {"stage": t["stage"], "usd": t["reply"]["total_cost_usd"]}
    return {"sessions": sessions, "total_usd": round(sum(s["usd"] for s in sessions.values()), 4)}


def check_cost(events, persona):
    spent = costs(events)
    cap = persona["expect"].get("max_cost_usd")
    status = "info" if cap is None else ("pass" if spent["total_usd"] <= cap else "fail")
    per = ", ".join(f"{s['stage']} ${s['usd']:.2f}" for s in spent["sessions"].values())
    return result("cost.total_usd", "Cost at list price, the last running total per session", status,
                  spent["total_usd"], per)


def why_stopped(events, stage):
    """Why a stage ended with an error, in a few words: the usage limit and when it resets
    when the reply says so, or else the error's own text."""
    error = next((e for e in events if e["type"] == "error" and e["stage"] == stage), None)
    last = (turns(events, stage) or [None])[-1]
    if error:
        turn, text = error["turn"], error["error"]
    elif last:
        turn, text = last["turn"], last["reply"].get("result") or ""
    else:
        return "stopped with an error before its first turn"
    limit = USAGE_LIMIT.search(text)
    if limit:
        reset = RESETS.search(text)
        when = f"; it resets {reset['when']}" if reset else "; the reply gives no reset time"
        return f"hit the {limit['which']} usage limit on turn {turn}{when}"
    return f"stopped with an error on turn {turn}: {' '.join(text.split())[:160] or 'no message'}"


def incomplete_stages(events):
    """The stages asked for that did not run to an end of their own, each with the reason.
    A stage that ended on its turn limit, stuck or on a network remote did end: its checks
    score what it did."""
    stop_after = events[0]["stop_after"]
    status = {e["stage"]: e["status"] for e in events if e["type"] == "snapshot"}
    stopped = next((e for e in events if e["type"] == "stopped"), None)
    out = {}
    for stage in STAGES[:STAGES.index(stop_after) + 1]:
        if status.get(stage) == "error":
            out[stage] = why_stopped(events, stage)
        elif stage not in status:
            out[stage] = (f"never ran: the run stopped in {stopped['stage']} ({stopped['reason']})"
                          if stopped else "never ran: the recording ends before it")
    return out


CHECKS = (check_turns_to_confirm, check_round1, check_pace_design, check_first_adr, check_flaw,
          check_week_scope, check_plan, check_v0_branch, check_v0_try_it, check_v0_starts,
          check_must_not_break, check_bare_ids, check_pr_sizes, check_report, check_planted,
          check_local_only, check_cost)


def score(events):
    header = events[0]
    persona = header["persona"]
    checks = [check(events, persona) for check in CHECKS]
    incomplete = incomplete_stages(events)
    for c in checks:
        stage = c["id"].split(".")[0]
        if stage in incomplete:
            c.update(status="incomplete", value=None, detail=f"{stage} {incomplete[stage]}")
    stages = {e["stage"]: e["status"] for e in events if e["type"] == "snapshot"}
    tally = {s: sum(1 for c in checks if c["status"] == s) for s in STATUSES}
    return {"persona": persona["id"], "stop_after": header["stop_after"],
            "checkout": header.get("checkout"), "stages": stages, "cost": costs(events),
            "finished": not incomplete, "incomplete": incomplete, "tally": tally, "checks": checks}


def report(scores):
    t = scores["tally"]
    lines = []
    if scores["incomplete"]:
        stage, why = next(iter(scores["incomplete"].items()))
        lines += [f"**The run did not finish.** {stage} {why}. Its checks, and those of any later "
                  "stage, are incomplete, not scored.", ""]
    tally = f"{t['pass']} passed, {t['fail']} failed, {t['n/a']} not applicable"
    if t["incomplete"]:
        tally += f", {t['incomplete']} incomplete"
    lines += [f"# Benchmark: {scores['persona']}", "",
              f"Checkout `{scores.get('checkout') or 'unknown'}`, stopped after {scores['stop_after']}. "
              f"{tally}. Cost ${scores['cost']['total_usd']:.2f} at list price.", "",
              "Stages: " + ", ".join(f"{k} {v}" for k, v in scores["stages"].items()), "",
              "| Result | Check | Value | Detail |", "|---|---|---|---|"]
    for c in scores["checks"]:
        value = "" if c["value"] in (None, [], {}) else str(c["value"])
        cells = [c["status"], c["title"], value[:60], c["detail"][:120]]
        lines.append("| " + " | ".join(x.replace("|", "/").replace("\n", " ") for x in cells) + " |")
    return "\n".join(lines) + "\n"
