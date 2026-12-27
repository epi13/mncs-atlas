#!/usr/bin/env python3
"""Deterministic Atlas refresh controller: safe local refresh to publication.

Local cycle (default)::

    lock -> tree safety -> registry build -> projection -> registry page
        -> Pages mirror sync -> site checks -> no-change report

Publication (``--publish``) additionally makes a narrowly scoped
deterministic commit of generated files only, then pushes the current
branch.  Merging to ``main`` stays a human/PR decision.

``--check`` is a dry run: discover, project, and validate without writing
anything into the working tree.

No timestamps enter committed output: the dashboard envelope carries only
the observed semantic epoch, and the no-change gate compares semantic
hashes, so re-running an unchanged world leaves the tree (and history)
untouched.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from projector.native_policy import PIPELINE, binary_decision
from projector.render import verify_envelope
from projector.validate import validate

STATE_DIR = Path.home() / ".local" / "share" / "mncs-atlas"
LOCK_PATH = STATE_DIR / "refresh.lock"
LOG_PATH = STATE_DIR / "refresh.log"

# The generated plan cannot expand the host write boundary.
WRITE_SCOPE = (
    "registry/compiled.json",
    "site/registry.json",
    "site/registry.html",
    "registry.json",
    "registry.html",
    "site/dashboard.html",
    "dashboard.html",
    "site/dashboard.json",
    "dashboard.json",
)

GENERATED = tuple(PIPELINE["outputs"])
if sorted(GENERATED) != sorted(WRITE_SCOPE):
    raise ValueError("MNCS publication plan differs from the permitted Git paths")

SERVICE_NAME = "mncs-atlas-refresh"


def run(*args: str, cwd: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, check=check)


def git_porcelain() -> list[str]:
    result = run("git", "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all")
    return [entry for entry in result.stdout.split("\0") if entry]


def dirty_outside_generated() -> list[str]:
    # Never collapse a rename to its destination or split a file name on LF.
    return [entry for entry in git_porcelain()
            if entry[:3] != " M " or entry[3:] not in GENERATED]


def head_dashboard_hash() -> str | None:
    completed = run("git", "show", "HEAD:site/dashboard.json", check=False)
    if completed.returncode != 0:
        return None
    try:
        return json.loads(completed.stdout).get("semantic_hash")
    except (json.JSONDecodeError, AttributeError):
        return None


def cmd_check() -> int:
    from projector.discover import discover
    from projector.project import project

    bundle = discover(atlas_root=ROOT)
    payload = project(bundle)
    errors = validate(payload)
    if errors:
        for error in errors:
            print(f"check: invalid: {error}", file=sys.stderr)
        return 2
    previous = head_dashboard_hash()
    changed = previous != payload["semantic_hash"]
    from registry.model import build_registry

    expected_registry = build_registry(output=None)
    stale_registry = []
    for relative in ("registry/compiled.json", "site/registry.json"):
        try:
            current_registry = json.loads((ROOT / relative).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            current_registry = None
        if current_registry != expected_registry:
            stale_registry.append(relative)
    print(
        json.dumps(
            {
                "mode": "check",
                "semantic_hash": payload["semantic_hash"],
                "committed_hash": previous,
                "would_change": changed,
                "freshness": payload["freshness"],
                "stale_registry_artifacts": stale_registry,
            },
            indent=2,
            sort_keys=True,
        )
    )
    site_check = run(sys.executable, "scripts/check_site.py", check=False)
    if site_check.returncode != 0:
        print(site_check.stdout, file=sys.stderr)
        return 2
    if stale_registry:
        print("check: registry artifact projection is stale: " + ", ".join(stale_registry), file=sys.stderr)
        return 2
    print("check: site checks passed")
    return 0


def push_commit(branch: str, commit: str):
    binary = os.environ.get("MNCS_ATLAS_NATIVE_RULES")
    if branch != run("git", "branch", "--show-current").stdout.strip():
        raise RuntimeError("branch changed before push")
    if not binary:
        return run("git", "push", "origin", f"{commit}:refs/heads/{branch}", check=False)
    from projector.native_records import library

    git = shutil.which("git")
    if not git:
        raise RuntimeError("Git unavailable")
    provider = os.environ.get("MNCS_ATLAS_GIT_PROVIDER", "argv")
    options = ("--library", str(library()), "--library", "mncs", "--no-cache")
    if provider == "process":
        return run(binary, "run-app", "mncs/publish.json", *options, "--grant-process",
                   f"atlas_git={git}", "--", git, branch, commit, check=False)
    if provider != "argv":
        raise ValueError("unknown Git provider")
    request = run(binary, "run-app", "mncs/git.json", *options, "--", branch, commit, check=False)
    if request.returncode:
        return request
    args = request.stdout.split("\0")
    if args != ["push", "origin", f"{commit}:refs/heads/{branch}"]:
        raise ValueError("out-of-scope Git request")
    return run(git, *args, check=False)


def cmd_refresh(publish: bool) -> int:
    offenders = dirty_outside_generated()
    if offenders:
        print(f"refresh: refusing staged or out-of-scope changes: {offenders!r}", file=sys.stderr)
        return 2
    branch = run("git", "branch", "--show-current").stdout.strip()
    head = run("git", "rev-parse", "HEAD").stdout.strip()
    if publish and not branch:
        print("refresh: publication requires an attached branch", file=sys.stderr)
        return 2
    # MNCS selects the order. Only these fixed effects are available.
    effects = {
        "registry": ("-m", "registry", "build"),
        "registry_copy": ("scripts/sync_registry_site.py",),
        "dashboard": ("-m", "projector", "project"),
        "registry_page": ("scripts/render_registry_page.py",),
        "mirror": ("scripts/sync_pages_root.py", "--dashboard-only"),
        "verify": ("scripts/check_site.py",),
    }
    steps = PIPELINE["refresh_steps"].split()
    if sorted(steps) != sorted(effects) or steps[-1] != "verify":
        raise ValueError("incomplete MNCS refresh sequence")
    for step in steps:
        completed = run(sys.executable, *effects[step], check=False)
        print(completed.stdout, end="")
        if completed.returncode:
            print(f"refresh: {step} failed: {completed.stderr}", file=sys.stderr)
            return 2

    data = json.loads((ROOT / "site/dashboard.json").read_bytes())
    errors = validate(data.get("projection"))
    valid = not errors and verify_envelope(data)
    scoped = (not dirty_outside_generated()
              and head == run("git", "rev-parse", "HEAD").stdout.strip()
              and branch == run("git", "branch", "--show-current").stdout.strip())
    previous = head_dashboard_hash()
    digest = data["semantic_hash"]
    changed = previous != digest
    action = binary_decision("publication", scoped, valid, changed, publish, bool(branch))
    if action == 0:
        print(f"refresh: rejected publication scope or envelope: {errors}", file=sys.stderr)
        return 2
    if action == 3:
        # All outputs are tracked. Path-limited commit excludes unrelated staged changes.
        run("git", "commit", "--only", "-m", f"atlas: dashboard projection {digest[7:19]}",
            "--", *GENERATED)
        commit = run("git", "rev-parse", "HEAD").stdout.strip()
        pushed = push_commit(branch, commit)
        if pushed.returncode:
            print("refresh: committed but push failed: " + pushed.stderr, file=sys.stderr)
            return 2
    print(json.dumps({"mode": "refresh", "semantic_hash": digest, "committed_hash": previous,
                      "changed": changed, "published": action == 3}, indent=2))
    return 0


def unit_files() -> tuple[Path, Path, Path]:
    unit_dir = ROOT / "systemd" / "user"
    return (
        unit_dir / f"{SERVICE_NAME}.service",
        unit_dir / f"{SERVICE_NAME}.timer",
        Path.home() / ".config" / "systemd" / "user",
    )


def cmd_install_schedule(cadence: str) -> int:
    service_src, timer_src, target_dir = unit_files()
    if not service_src.is_file() or not timer_src.is_file():
        print("schedule: unit files missing from systemd/user", file=sys.stderr)
        return 2
    target_dir.mkdir(parents=True, exist_ok=True)
    timer_text = timer_src.read_text(encoding="utf-8")
    service_text = service_src.read_text(encoding="utf-8").replace("@ATLAS_ROOT@", str(ROOT))
    (target_dir / service_src.name).write_text(service_text, encoding="utf-8")
    (target_dir / timer_src.name).write_text(
        timer_text.replace("OnCalendar=Mon *-*-* 07:13:00", f"OnCalendar={cadence}"),
        encoding="utf-8",
    )
    for command in (
        ("systemctl", "--user", "daemon-reload"),
        ("systemctl", "--user", "enable", "--now", f"{SERVICE_NAME}.timer"),
    ):
        completed = subprocess.run(list(command), capture_output=True, text=True, check=False)
        if completed.returncode != 0:
            print(completed.stderr, file=sys.stderr)
            return 2
    print(f"schedule: installed {SERVICE_NAME}.timer ({cadence}); logs at {LOG_PATH}")
    return 0


def cmd_uninstall_schedule() -> int:
    _, _, target_dir = unit_files()
    subprocess.run(
        ("systemctl", "--user", "disable", "--now", f"{SERVICE_NAME}.timer"),
        capture_output=True,
        check=False,
    )
    for name in (f"{SERVICE_NAME}.service", f"{SERVICE_NAME}.timer"):
        try:
            (target_dir / name).unlink()
        except OSError:
            pass
    subprocess.run(("systemctl", "--user", "daemon-reload"), capture_output=True, check=False)
    print("schedule: uninstalled")
    return 0


def cmd_schedule_status() -> int:
    completed = subprocess.run(
        ("systemctl", "--user", "status", f"{SERVICE_NAME}.timer"),
        capture_output=True,
        text=True,
        check=False,
    )
    print(completed.stdout or completed.stderr)
    if LOG_PATH.is_file():
        print(f"--- {LOG_PATH} (tail) ---")
        print("\n".join(LOG_PATH.read_text(encoding="utf-8").splitlines()[-15:]))
    else:
        print(f"no log yet at {LOG_PATH}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="atlas_refresh")
    parser.add_argument("--check", action="store_true", help="dry run: no writes")
    parser.add_argument("--publish", action="store_true", help="commit and push when changed")
    parser.add_argument("--install-schedule", action="store_true")
    parser.add_argument("--uninstall-schedule", action="store_true")
    parser.add_argument("--schedule-status", action="store_true")
    parser.add_argument(
        "--cadence",
        default="Mon *-*-* 07:13:00",
        help="systemd OnCalendar for --install-schedule",
    )
    args = parser.parse_args(argv)

    if args.install_schedule:
        return cmd_install_schedule(args.cadence)
    if args.uninstall_schedule:
        return cmd_uninstall_schedule()
    if args.schedule_status:
        return cmd_schedule_status()
    if args.check:
        return cmd_check()

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with LOCK_PATH.open("a+") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("refresh: another refresh holds the lock; exiting", file=sys.stderr)
            return 3
        return cmd_refresh(args.publish)


if __name__ == "__main__":
    raise SystemExit(main())
