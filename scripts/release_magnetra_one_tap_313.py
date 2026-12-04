#!/usr/bin/env python3
"""Owner-selected release of PR #313, stage run 47400879175.

Only immutable version 4543f6fb, with the previous verified version retained.
Static asset and provider catalog reads only; no provider searches or uploads.
"""
from __future__ import annotations

import os
import subprocess

from deploy_magnetra_auto_pause_once import ROOT, Stop, UUID, snapshot, stable, wait_for, _wrangler_deploy
from release_magnetra_20261028 import candidate_baseline, critical_binding_guard, rollback_if_safe
from release_magnetra_hide_anime_mikan import catalog_guard
from release_magnetra_ro_it_12 import verify_all_assets, verify_public_with_html_settle

REVIEWED = "6a13c053c7de98e88e9a0d6a719aeb5ca894755f"
NEW = "4543f6fb-0fae-4794-91c0-1bc2cac0ad1f"
APP_BLOB = "1dad5b3918999c4be45e6f446789907c21b9d7d3"
RSS_BLOB = "c471f88520ca7a744f8a2c4eff911bfc4f534138"
PROVIDERS_BLOB = "edb0f29c9029abd32d9043ee15f456a38aa5486f"
OLD = "a970b495-6362-4535-8239-49892869bf59"  # Confirmed live by run 47397753956.
ACTION = "PROMOTE_REVIEWED_313"
DEPLOYED_PATHS = ("web", "worker/src", "worker/wrangler.jsonc")

def git(*args):
    try:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL, timeout=15).strip()
    except (OSError, subprocess.SubprocessError):
        raise Stop("REVIEWED_SOURCE_NOT_VERIFIED") from None

def source_guard():
    git("merge-base", "--is-ancestor", REVIEWED, "HEAD")
    if git("diff", "--name-only", REVIEWED, "HEAD", "--", *DEPLOYED_PATHS):
        raise Stop("DEPLOYED_SOURCE_CHANGED_AFTER_STAGE")
    if git("hash-object", "web/app.js") != APP_BLOB:
        raise Stop("REVIEWED_APP_MISMATCH")
    if git("hash-object", "worker/src/bt4g-rss.mjs") != RSS_BLOB:
        raise Stop("REVIEWED_RSS_MISMATCH")
    if git("hash-object", "worker/src/providers.mjs") != PROVIDERS_BLOB:
        raise Stop("REVIEWED_PROVIDER_ADAPTER_MISMATCH")

def run(action, expected_old):
    if action not in ("READ_ONLY", ACTION):
        raise Stop("NO_RELEASE_ACTION")
    source_guard()
    deployment, split = snapshot()
    old = candidate_baseline(split)
    if NEW == old:
        raise Stop("CANDIDATE_ALREADY_LIVE")
    if action == ACTION and (expected_old != OLD or old != OLD):
        raise Stop("ACTIVE_VERSION_CHANGED_OR_NOT_APPROVED")
    critical_binding_guard(old)
    critical_binding_guard(NEW)
    catalog_guard(None)
    stable(deployment, split)
    print("REVIEWED_313_BASELINE:" + old + "@100")
    print("REVIEWED_313_CANDIDATE:" + NEW + "@0")
    if old != OLD:
        print("BASELINE_CHANGED: do not promote; review current deployment")
    if action == "READ_ONLY":
        return

    wrote_canary = False
    try:
        zero = {old: 100, NEW: 0}
        if split != zero:
            wrote = _wrangler_deploy([old+"@100%", NEW+"@0%"], "Magnetra #313: zero traffic verification")
            deployment = wait_for(deployment, split, zero, wrote)
        verify_all_assets(NEW, deployment, zero)
        catalog_guard(NEW)
        stable(deployment, zero)

        canary = {old: 95, NEW: 5}
        wrote_canary = True
        wrote = _wrangler_deploy([old+"@95%", NEW+"@5%"], "Magnetra #313: 5% canary")
        deployment = wait_for(deployment, zero, canary, wrote)
        verify_all_assets(NEW, deployment, canary)
        catalog_guard(NEW)
        stable(deployment, canary)

        full = {old: 0, NEW: 100}
        wrote = _wrangler_deploy([old+"@0%", NEW+"@100%"], "Magnetra #313: promote verified candidate")
        deployment = wait_for(deployment, canary, full, wrote)
        verify_public_with_html_settle(deployment, full)
        catalog_guard(None)
        stable(deployment, full)
        print("MAGNETRA_313_LIVE_VERIFIED:" + NEW)
        print("BT4G_LIVE_RSS_ACCEPTANCE=NOT_TESTED")
    except (Stop, ValueError, KeyError, TypeError, OSError):
        if wrote_canary:
            rollback_if_safe(old, NEW)
        raise

if __name__ == "__main__":
    try:
        run(os.environ.get("RELEASE_ACTION", ""), os.environ.get("EXPECTED_OLD", ""))
    except (Stop, ValueError, KeyError, TypeError, OSError) as e:
        print("MAGNETRA_313_STOP:" + (str(e) if isinstance(e, Stop) else type(e).__name__))
        raise SystemExit(1) from None
