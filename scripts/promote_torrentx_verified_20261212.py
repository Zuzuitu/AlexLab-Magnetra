#!/usr/bin/env python3
"""Promote ONLY the already tested immutable TorrentX version; no uploads or source probes."""
import os
import re
import subprocess

from deploy_magnetra_auto_pause_once import ROOT, Stop, snapshot, stable, wait_for, _wrangler_deploy
from deploy_magnetra_zero_percent import _get_api
from inspect_companion_binding_readonly import Stop as AccountStop, account_list, verify_account_scripts, validated_source
from inspect_magnetra_fix_stage import binding_pairs
from release_magnetra_20261028 import critical_binding_guard
from release_magnetra_ro_it_12 import verify_all_assets, verify_public_with_html_settle
from release_magnetra_hide_anime_mikan import catalog_guard
from stage_torrentx_candidate_20261212 import verify_health, verify_candidate_catalog, FLAG

REVIEWED = "afc92d76c72bcca2cc945d55ca88d0508613b9be"
STAGE_RUN = 49011208149
OLD = "4543f6fb-0fae-4794-91c0-1bc2cac0ad1f"
NEW = "84e909c2-9a76-4a60-b023-3e5d988867de"
ZERO = {OLD: 100, NEW: 0}
CANARY = {OLD: 95, NEW: 5}
FULL = {OLD: 0, NEW: 100}
PROMOTE = "PROMOTE_TORRENTX_84E909C2"
RESTORE = "RESTORE_MAGNETRA_4543F6FB"

def git(*args):
    try:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL, timeout=15).strip()
    except (OSError, subprocess.SubprocessError):
        raise Stop("REVIEWED_SOURCE_NOT_VERIFIED") from None

def source_guard():
    git("merge-base", "--is-ancestor", REVIEWED, "HEAD")
    if git("diff", "--name-only", REVIEWED, "HEAD", "--", "web", "worker"):
        raise Stop("DEPLOYED_SOURCE_CHANGED_AFTER_STAGE")
    if git("status", "--porcelain", "--untracked-files=no"):
        raise Stop("TRACKED_CHECKOUT_MODIFIED")
    validated_source()

def guard_bindings():
    for version in (OLD, NEW):
        critical_binding_guard(version)
    if (FLAG, "plain_text") not in binding_pairs(_get_api("/versions/" + NEW)):
        raise Stop("TORRENTX_FLAG_BINDING_UNVERIFIED")

def known_split(expected):
    dep, shares = snapshot()
    if shares != expected or not dep.get("id"):
        raise Stop("EXPECTED_TRAFFIC_SPLIT_CHANGED")
    return dep

def restore_exact():
    """Never write against an unknown deployment or other version."""
    dep, shares = snapshot()
    if shares == ZERO:
        print("TORRENTX_ROLLBACK_NOT_NEEDED")
        return
    if shares not in (CANARY, FULL):
        raise Stop("ROLLBACK_REFUSED_UNKNOWN_SPLIT")
    guard_bindings()
    stable(dep, shares)
    wrote = _wrangler_deploy([OLD+"@100%", NEW+"@0%"], "Magnetra TorrentX exact rollback")
    restored = wait_for(dep, shares, ZERO, wrote)
    verify_health(None, False)
    catalog_guard(None)
    stable(restored, ZERO)
    print("TORRENTX_ROLLBACK_CONFIRMED=" + OLD)

def promote():
    first = known_split(ZERO)
    guard_bindings()
    verify_health(None, False)
    verify_health(NEW, True)
    verify_candidate_catalog(NEW)
    verify_all_assets(NEW, first, ZERO)
    stable(first, ZERO)
    print("TORRENTX_PROMOTION_PREFLIGHT_PASS: stage_run=" + str(STAGE_RUN), flush=True)
    attempted = False
    try:
        attempted = True
        wrote = _wrangler_deploy([OLD+"@95%", NEW+"@5%"], "Magnetra verified TorrentX five-percent canary")
        canary = wait_for(first, ZERO, CANARY, wrote)
        verify_health(NEW, True)
        verify_health(OLD, False)
        verify_candidate_catalog(NEW)
        verify_all_assets(NEW, canary, CANARY)
        stable(canary, CANARY)
        print("TORRENTX_CANARY_PASS", flush=True)
        wrote = _wrangler_deploy([OLD+"@0%", NEW+"@100%"], "Magnetra verified TorrentX full promotion")
        full = wait_for(canary, CANARY, FULL, wrote)
        verify_public_with_html_settle(full, FULL)
        verify_health(None, True)
        verify_candidate_catalog(None)
        guard_bindings()
        stable(full, FULL)
        print("TORRENTX_PRODUCTION_VERIFIED=" + NEW, flush=True)
        print("TORRENTX_ROLLBACK_VERSION=" + OLD, flush=True)
        print("IPHONE_PHYSICAL_ACCEPTANCE_PENDING; legacy Rock64 service unchanged", flush=True)
    except (Stop, AccountStop, ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError):
        if attempted:
            try:
                restore_exact()
            except (Stop, AccountStop, ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError):
                print("TORRENTX_ROLLBACK_NOT_VERIFIED; inspect actual split", flush=True)
        raise

def run(action):
    if action not in (PROMOTE, RESTORE):
        raise Stop("NO_EXPLICIT_RELEASE_ACTION")
    source_guard()
    verify_account_scripts(account_list())
    if action == PROMOTE:
        promote()
    else:
        restore_exact()

def main():
    action = os.environ.get("TORRENTX_RELEASE_ACTION", "")
    if action not in (PROMOTE, RESTORE):
        print("NO_EXPLICIT_RELEASE_ACTION")
        return 2
    try:
        run(action)
        return 0
    except (Stop, AccountStop, ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError) as e:
        msg = str(e) if isinstance(e, (Stop, AccountStop)) else type(e).__name__
        if not re.fullmatch(r"[A-Z0-9_]{1,120}", msg):
            msg = "RELEASE_GATE_UNVERIFIED"
        print("TORRENTX_RELEASE_STOP:" + msg)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
