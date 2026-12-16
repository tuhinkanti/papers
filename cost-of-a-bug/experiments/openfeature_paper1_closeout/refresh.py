"""Refresh field-study supplements locally as the registered OpenFeature study accumulates receipts."""
import argparse
from datetime import datetime, timedelta, timezone
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
FIELD = ROOT.parent
MONITOR = ROOT / "refresh-status.json"
WAVE = Path.home() / "Documents/Code Review Improvements/human_packets"


def read(path):
    return json.loads(path.read_bytes())


def clock():
    return datetime.now(timezone.utc)


def save(data):
    with tempfile.NamedTemporaryFile(dir=ROOT, mode="w", delete=False) as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, MONITOR)


def fingerprint():
    panel = FIELD / "prospective-panel"
    # The separate coordinator changes its heartbeat even when there are no new data.
    scores = read(panel / "score.json")
    scores.pop("intake_as_of", None)
    registry = read(panel / "reviews.json")["prs"]
    intake = read(FIELD / "prospective" / "status.json")
    coverage = {k: intake.get(k) for k in ("as_of", "new_openings", "observed_eligible", "verified_pins", "capture_status_counts")}
    window_closed = clock() >= enrollment_end()
    final_due = clock() >= enrollment_end() + timedelta(days=4)
    enroll_state = read(FIELD / "prospective/monitor.json").get("state")
    grade_closed = read(panel / "monitor.json").get("stage") == "closed"
    census_complete = read(FIELD / "prospective/review-queue/status.json").get("closing_census_complete")
    wave_private = WAVE / "ORGANIZER_PRIVATE"
    returns = [ROOT / "human/returned/ratings.json", *wave_private.glob("completed_ratings/Packet[12]*.json"),
               *wave_private.glob("keys/Packet[12]*_key.json")]
    return_hashes = {str(p): sha256(p.read_bytes()).hexdigest() for p in returns if p.is_file()}
    closure = [window_closed, final_due, grade_closed, census_complete,
               enroll_state if enroll_state in {"window_closed", "final_reconciliation_incomplete"} else "open"]
    contents = json.dumps([scores, registry, coverage, closure, return_hashes], sort_keys=True, separators=(",", ":"))
    return sha256(contents.encode()).hexdigest()


def enrollment_end():
    end = read(FIELD / "prospective" / "lock.json")["end_utc"]
    return datetime.fromisoformat(end.replace("Z","+00:00"))


def run_helpers():
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")
    for script in (ROOT/"field_readout.py", ROOT/"cost"/"account.py", ROOT/"human"/"build.py", ROOT/"release_readiness.py"):
        p = subprocess.run([sys.executable,"-B",str(script)], env=env, cwd=ROOT, capture_output=True, text=True, timeout=300)
        if p.returncode:
            raise ValueError(script.name+": "+(p.stderr or p.stdout)[-1200:].strip())


def refresh(watch):
    with (ROOT/".refresh.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX|fcntl.LOCK_NB)
        state = read(MONITOR) if MONITOR.exists() else {}
        deadline = enrollment_end() + timedelta(days=4)
        while True:
            state.update(pid=os.getpid(), checked_at=clock().isoformat(),
                         grade_cutoff_utc=deadline.isoformat(), mode="watch" if watch else "once")
            try:
                sig = fingerprint()
                if sig != state.get("processed") or not (ROOT/"release-readiness.json").exists() or not watch:
                    run_helpers()
                    if fingerprint() != sig:
                        raise ValueError("Coordinator published new data during refresh. Retry on the next check.")
                    state.update(processed=sig, refreshed_at=clock().isoformat())
                field = read(ROOT / "field_readout.json")["prospective"]
                key = read(ROOT / "human/organizer.json")
                state.update(state="following", field_as_of=field["as_of"], packet_version=key["version"],
                             primary_eligible=field["eligible_primary"]["all"]["prs"],
                             primary_scored=field["common_panel_complete"]["all"]["prs"])
                state.pop("error",None)
                # Wait for upstream to process the cutoff as well as the clock.
                upstream = read(FIELD / "prospective-panel/monitor.json")
                enrollment = read(FIELD / "prospective/monitor.json")
                if clock() >= deadline and upstream.get("stage") == "closed" and enrollment.get("state") in {
                        "window_closed","final_reconciliation_incomplete"}:
                    readiness = read(ROOT / "release-readiness.json")
                    state["enrollment_close_status"] = enrollment["state"]
                    if readiness["field_human_complete"] and readiness["wave1_packets_complete"]:
                        state["state"] = "closed_for_author_review"
                        save(state)
                        return
                    state["state"] = "window_closed_awaiting_human"
                save(state)
            except (ValueError,OSError,KeyError,subprocess.SubprocessError) as error:
                state.update(state="refresh_pending", error=str(error))
                save(state)
                if not watch:
                    raise
            if not watch:
                return
            time.sleep(600)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch",action="store_true",help="follow new local receipts through grading and the return of field and Wave-1 ratings")
    args=parser.parse_args()
    try:
        refresh(args.watch)
    except BlockingIOError:
        sys.exit("Another closeout refresher owns the lock.")
