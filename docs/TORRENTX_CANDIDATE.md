# Magnetra TorrentX BTDigg candidate

**Source-only; disabled by default.** Do not deploy this branch to production or overwrite the installed pilot automatically.

- Upstream TorrentX 0.4.6: pinned 4d169eb8cb51395f34c8eb3ddb5be2c981368193.
- Rock64: existing dedicated Node 22 and compiled dist/index.js; no build required. The installed earlier server is independent of this candidate.
- 9696: loopback only, existing separate credential file /etc/magnetra-torrentx/api-token. Candidate API additionally requires systemd StateDirectory=magnetra-torrentx, StateDirectoryMode=0700 and the existing LoadCredential=api-token configuration. Cooldown state stores only a deadline and in-flight marker, never queries or magnets. First startup waits 30s; interrupted request after reboot waits at least 30 minutes. Confirmed upstream Retry-After is respected, no automatic retry. Corrupt state fails closed.
- 8798: existing gateway, optional exact route /v1/torrentx/search. Needs a separately approved systemd drop-in LoadCredential=torrentx-api-token:/etc/magnetra-torrentx/api-token plus pinned candidate Python module and dispatcher, with backup and local health checks. No change to the other gateway paths. No new tunnel.
- Worker: use existing MAGNETRA_GATEWAY_TOKEN; candidate explicitly requires MAGNETRA_TORRENTX_ENABLED=1. Unset flag preserves legacy behavior. Only an independently authorized, immutable 0% candidate should enable it initially; no direct production deploy. Candidate-only /api/health btdiggEngine fingerprint proves code selection, not origin reachability. Search retains provider btdigg and existing relevance; cache is independent. Unknown seeders remain null. Source error never triggers legacy fallback.
- This is not a full TorrentX multi-source engine replacement. No Android or PWA UI changes, no Flud changes, no automatic Chromium shutdown.

## Offline verification

From this repository root, not from the upstream TorrentX directory:

    python3 scripts/check-project-invariants.py
    python3 -B -m unittest discover -s rock64 -p 'test_torrentx_gateway.py' -v
    node --test worker/test/torrentx-rock64.test.mjs worker/test/torrentx-local-api.test.mjs

The tests use local fixtures only. Do not query BTDigg during CI.

## Activation gates

1. Review and pass existing CI, including full invariant/Worker/Rock64 suites.
2. On physical Rock64, verify installed files, backup current service and 8798 dispatcher, install candidate files with appropriate ownership, and use only a separately approved guarded service restart. Confirm private local auth/invalid query without a source request. Confirm independent 8796/8797/8798 health. Preserve rollback and rate limit state.
3. Investigate current Cloudflare 403 in the authorized dashboard by Ray ID. Do not weaken WAF or follow redirects. Separately stage immutable Worker candidate, existing secret, and explicit activation flag at 0%. Validate candidate health fingerprint and at most one benign source query; stop on 403/429/challenge. No auto fallback.
4. Only after owner-approved staged verification and iPhone acceptance, promote under existing guarded workflow. Legacy rollback: disable flag via guarded deployment, retain cooldown and never retry blocked source traffic via legacy.

## Physical gateway acceptance and UI candidate

Owner verified the pinned local installation, auth and durable state checks, and 10/10 source-owned magnet identities through 8798→9696 in 3072 ms. Browser Integrity Check was confirmed as the earlier direct diagnostic 403; leave WAF unchanged. Conditional PWA catalog capability exposes BTDigg only with an enabled, credentialed candidate, preserves the other 35 hidden IDs and 46 API adapters. Candidate uses dedicated /api/torrentx/search; no automatic Chromium retry/fallback. Existing saved choices are not overwritten. Production and iPhone acceptance remain pending.

## Manual stage-and-test

After CI and merge, select Magnetra TorrentX - Stage and Test (0% traffic), branch main, action STAGE_TEST_TORRENTX_0, reviewed_source = exact reviewed main SHA. The stage must verify existing baseline, bindings and assets and one fresh original-source Ubuntu sample while current production remains 100%. Success prints TORRENTX_STAGED_VERIFIED and TORRENTX_WORKER_LIVE_PASS. Do not rerun blindly after any error; inspect the actual split. Promotion is separate.

## Verified stage and exact promotion

Run 49011208149: real candidate 84e909c2-9a76-4a60-b023-3e5d988867de at 0%, five valid magnets in 2880 ms, 296/296 tests; old 4543f6fb-0fae-4794-91c0-1bc2cac0ad1f stays 100%. The new manual promotion workflow accepts only the pinned reviewed stage and rollback. Choose PROMOTE_TORRENTX_84E909C2 on main after the promotion PR passes CI and merges. No SHA or version entry is required. RESTORE_MAGNETRA_4543F6FB is an explicit rollback option, not an automatic source fallback. No new upload or live probe in the release workflow. Physical iPhone acceptance remains pending.
