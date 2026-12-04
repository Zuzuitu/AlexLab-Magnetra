# Magnetra #311 — BTDigg pause / BT4G picker release, 2026-12-04

- Reviewed source: `95e4acb4d60806e9e37326037be3df73f06edf72` (PR #311).
- Stage workflow #6, [run 47396605413](https://github.com/Zuzuitu/AlexLab-Magnetra/actions/runs/47396605413): SUCCESS; uploaded immutable candidate `a970b495-6362-4535-8239-49892869bf59`. Staging is not production deployment.
- Last confirmed active version (2026-11-26, rollout run 45859793149): `d5e515bd-f286-4c93-8b0e-7124ee75620c`. Must match live baseline before any traffic change.
- Run the new manual release workflow only on main. Default READ_ONLY; PROMOTE_REVIEWED_311 explicitly authorizes this exact immutable version with the previous active version kept as rollback. Verify bindings, reviewed static assets and all 46 catalog entries at zero, canary and full traffic. Stop on unknown/raced baseline or failed check. No source requests, new version upload, DNS or Rock64 changes.
- BT4G uses existing `bt4gprx.com` adapter; no new proxies. Historical HTTP403 is preserved as audit evidence; live BT4G availability and iPhone acceptance remain unverified. BTDigg is paused in the PWA, not deleted; all 46 original API adapters remain.
- Production publication: NOT YET VERIFIED.
