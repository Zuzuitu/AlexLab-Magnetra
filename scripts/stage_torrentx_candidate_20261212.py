#!/usr/bin/env python3
"""Manual immutable TorrentX stage. Old 100%, candidate 0%, one benign source probe."""
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

from deploy_magnetra_auto_pause_once import ROOT, Stop, UUID, NoRedirect, snapshot, stable, wait_for, uploaded_version_id, _wrangler_deploy
from deploy_magnetra_zero_percent import _get_api
from inspect_companion_binding_readonly import Stop as AccountStop, account_list, verify_account_scripts, validated_source
from inspect_magnetra_fix_stage import binding_pairs
from release_magnetra_20261028 import critical_binding_guard
from release_magnetra_hide_anime_mikan import catalog_guard
from release_magnetra_ro_it_12 import verify_all_assets

ACTION = "STAGE_TEST_TORRENTX_0"
ACTIVE = "4543f6fb-0fae-4794-91c0-1bc2cac0ad1f"
BASELINE = {ACTIVE: 100, "a970b495-6362-4535-8239-49892869bf59": 0}
FLAG = "MAGNETRA_TORRENTX_ENABLED"
QUERY = "Ubuntu 24.04"
PROBE = "/api/torrentx/search?" + urllib.parse.urlencode({"q": QUERY, "providers": "btdigg", "category": "all"})
SAFE_CODES = {"RATE_LIMIT", "RATE_LIMIT_COOLDOWN", "BTDIGG_LOCAL_PACING", "TIMEOUT", "CHALLENGE", "ACCESS_DENIED", "REDIRECT_BLOCKED", "UPSTREAM_ERROR", "PROVIDER_ERROR"}


def source_guard(expected):
    if not re.fullmatch(r"[a-f0-9]{40}", expected or ""):
        raise Stop("EXACT_REVIEWED_SOURCE_SHA_REQUIRED")
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True, stderr=subprocess.DEVNULL, timeout=10).strip()
    if git("rev-parse", "HEAD") != expected or git("status", "--porcelain", "--untracked-files=no"):
        raise Stop("CHECKOUT_NOT_EXACT_REVIEWED_SOURCE")
    cfg = validated_source()
    if FLAG in cfg.get("vars", {}):
        raise Stop("CANONICAL_FLAG_MUST_BE_ABSENT")
    app = (ROOT / "web/app.js").read_text()
    worker = (ROOT / "worker/src/index.mjs").read_text()
    if ('engine==="torrentx-candidate"' not in app or 'useTorrentX?"/api/torrentx/search":"/api/search"' not in app
            or 'id==="btdigg"&&!useTorrentX' not in app or 'url.pathname==="/api/torrentx/search"' not in worker):
        raise Stop("TORRENTX_SOURCE_GUARD")
    return cfg


def upload_only(cfg):
    config = dict(cfg)
    config["vars"] = {**cfg.get("vars", {}), FLAG: "1"}
    config["secrets"] = {"required": ["BTDIGG_GATEWAY_TOKEN", "MAGNETRA_GATEWAY_TOKEN"]}
    temporary = ROOT / "worker/.wrangler-torrentx-stage-only.jsonc"
    fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(config, f)
        p = subprocess.run(["npx", "--yes", "wrangler@4.102.0", "versions", "upload",
                            "--config", str(temporary), "--keep-vars",
                            "--message", "Magnetra TorrentX immutable stage only"],
                           cwd=ROOT, capture_output=True, text=True, timeout=220, check=False)
        if p.returncode:
            raise Stop("IMMUTABLE_UPLOAD_FAILED")
        version = uploaded_version_id(p.stdout + "\n" + p.stderr)
        if version in BASELINE:
            raise Stop("IMMUTABLE_VERSION_COLLISION")
        print("TORRENTX_CANDIDATE_VERSION=" + version, flush=True)
        return version
    finally:
        temporary.unlink(missing_ok=True)


def get_json(path, version=None):
    if path not in ("/api/health", "/api/providers", PROBE):
        raise Stop("UNAPPROVED_API_ROUTE")
    if path == PROBE and not version:
        raise Stop("LIVE_SEARCH_WITHOUT_VERSION_OVERRIDE")
    headers = {"Accept": "application/json", "Accept-Encoding": "identity", "Cache-Control": "no-store",
               "User-Agent": "AlexLab-Magnetra-TorrentX-Candidate/1.0"}
    if version is not None:
        if not UUID.fullmatch(version):
            raise Stop("INVALID_VERSION_OVERRIDE")
        headers["Cloudflare-Workers-Version-Overrides"] = 'alexlab-magnetra="' + version + '"'
    request = urllib.request.Request("https://index.alexlab.media" + path, headers=headers, method="GET")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=32) as response:
            if response.status != 200 or "application/json" not in response.headers.get("content-type", ""):
                raise Stop("CANDIDATE_HTTP_OR_CONTENT_TYPE_MISMATCH")
            raw = response.read(1_000_001)
    except urllib.error.HTTPError as error:
        code = error.code
        error.close()
        raise Stop("CANDIDATE_HTTP_" + str(code)) from None
    except (urllib.error.URLError, OSError, TimeoutError):
        raise Stop("CANDIDATE_TRANSPORT_UNVERIFIED") from None
    if len(raw) > 1_000_000:
        raise Stop("CANDIDATE_RESPONSE_TOO_LARGE")
    body = json.loads(raw)
    if not isinstance(body, dict):
        raise Stop("CANDIDATE_RESPONSE_SCHEMA")
    return body


def verify_health(version, enabled):
    body = get_json("/api/health", version)
    if body.get("ok") is not True or body.get("total") != 46:
        raise Stop("CANDIDATE_HEALTH_UNVERIFIED")
    if body.get("btdiggEngine") != ("torrentx-candidate" if enabled else None):
        raise Stop("VERSION_ROUTING_FINGERPRINT_UNVERIFIED")


def verify_candidate_catalog(version):
    body = get_json("/api/providers", version)
    providers = body.get("providers")
    if not isinstance(providers, list) or not all(isinstance(p, dict) for p in providers):
        raise Stop("CANDIDATE_CATALOG_SCHEMA")
    ids = {p.get("id") for p in providers}
    if (body.get("btdiggEngine") != "torrentx-candidate" or len(providers) != 46 or len(ids) != 46
            or not any(p.get("id") == "btdigg" and p.get("ported") is True for p in providers)):
        raise Stop("CANDIDATE_CATALOG_UNVERIFIED")


def validate_search(body):
    if body.get("query") != QUERY or not isinstance(body.get("errors"), list):
        raise Stop("TORRENTX_SEARCH_SCHEMA")
    if body["errors"]:
        first = body["errors"][0]
        code = first.get("code") if isinstance(first, dict) else None
        raise Stop("TORRENTX_SEARCH_STOP_" + (code if isinstance(code, str) and code in SAFE_CODES else "UNCLASSIFIED"))
    stats, rows = body.get("stats"), body.get("results")
    if not isinstance(stats, list) or len(stats) != 1 or not isinstance(stats[0], dict):
        raise Stop("TORRENTX_PROVIDER_STAT_UNVERIFIED")
    stat = stats[0]
    if (stat.get("provider") != "btdigg" or stat.get("ok") is not True or stat.get("cacheMode")
            or body.get("warnings") != [] or not isinstance(rows, list) or not 1 <= len(rows) <= 60
            or stat.get("count") != len(rows) or body.get("total") != len(rows)
            or type(stat.get("rawCount")) is not int or stat["rawCount"] < len(rows)):
        raise Stop("TORRENTX_LIVE_RESULTS_NOT_PROVEN")
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise Stop("TORRENTX_ROW_SCHEMA")
        identity, magnet = row.get("id"), row.get("magnet")
        if (row.get("provider") != "btdigg" or row.get("engine") != "torrentx"
                or not isinstance(row.get("name"), str) or not row["name"].strip()
                or row.get("seeders") is not None or row.get("peers") is not None
                or not isinstance(identity, str) or not re.fullmatch(r"btdigg:[a-f0-9]{40}", identity)
                or not isinstance(magnet, str) or not 1 <= len(magnet) <= 12000):
            raise Stop("TORRENTX_RESULT_ATTRIBUTION")
        parts = urllib.parse.urlsplit(magnet)
        xt = urllib.parse.parse_qs(parts.query).get("xt", [])
        if parts.scheme != "magnet" or [v.lower() for v in xt] != ["urn:btih:" + identity[7:]] or identity in seen:
            raise Stop("TORRENTX_MAGNET_IDENTITY")
        seen.add(identity)
    return len(rows)


def run(expected):
    cfg = source_guard(expected)
    verify_account_scripts(account_list())
    before, shares = snapshot()
    if shares != BASELINE:
        raise Stop("EXPECTED_313_BASELINE_CHANGED")
    for v in BASELINE:
        critical_binding_guard(v)
    verify_health(None, False)
    catalog_guard(None)
    stable(before, shares)
    print("TORRENTX_BASELINE_PASS: old100/previous0", flush=True)
    new = upload_only(cfg)
    critical_binding_guard(new)
    if (FLAG, "plain_text") not in binding_pairs(_get_api("/versions/" + new)):
        raise Stop("TORRENTX_FLAG_BINDING_UNVERIFIED")
    stable(before, shares)
    zero = {ACTIVE: 100, new: 0}
    wrote = _wrangler_deploy([ACTIVE + "@100%", new + "@0%"], "Magnetra TorrentX zero-traffic verification only")
    dep = wait_for(before, shares, zero, wrote)
    print("TORRENTX_ZERO_SLOT_PASS: old100/candidate0", flush=True)
    verify_all_assets(new, dep, zero)
    catalog_guard(new)
    verify_health(None, False)
    verify_health(new, True)
    verify_candidate_catalog(new)
    stable(dep, zero)
    print("TORRENTX_VERSION_FINGERPRINT_PASS", flush=True)
    # No automatic retry or cached acceptance. Exactly one benign source query.
    start = time.monotonic()
    count = validate_search(get_json(PROBE, new))
    stable(dep, zero)
    print("TORRENTX_WORKER_LIVE_PASS: results=" + str(count) + " valid_magnets=" + str(count)
          + " duration_ms=" + str(round((time.monotonic()-start)*1000)), flush=True)
    print("TORRENTX_STAGED_VERIFIED=" + new, flush=True)
    print("PRODUCTION_TRAFFIC_UNCHANGED: old100/candidate0", flush=True)
    return 0


def main():
    if os.environ.get("TORRENTX_STAGE_ACTION") != ACTION:
        print("NO_EXPLICIT_STAGE_APPROVAL")
        return 2
    try:
        return run(os.environ.get("TORRENTX_REVIEWED_SOURCE", ""))
    except (Stop, AccountStop, ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError) as e:
        msg = str(e) if isinstance(e, (Stop, AccountStop)) else type(e).__name__
        if not re.fullmatch(r"[A-Z0-9_]{1,120}", msg):
            msg = "STAGE_GATE_UNVERIFIED"
        print("TORRENTX_STAGE_STOP:" + msg, flush=True)
        print("NO_PROMOTION_ATTEMPTED; inspect actual split before another action", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
