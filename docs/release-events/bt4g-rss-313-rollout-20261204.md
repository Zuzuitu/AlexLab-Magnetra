# Magnetra #313 RSS rollout, 2026-12-04

- Reviewed commit: `6a13c053c7de98e88e9a0d6a719aeb5ca894755f`. Stage #7 ([run 47400879175](https://github.com/Zuzuitu/AlexLab-Magnetra/actions/runs/47400879175)): SUCCESS, 285 tests passed; candidate `4543f6fb-0fae-4794-91c0-1bc2cac0ad1f`, zero production traffic.
- Previous production version: `a970b495-6362-4535-8239-49892869bf59`, confirmed by [run 47397753956](https://github.com/Zuzuitu/AlexLab-Magnetra/actions/runs/47397753956). This must still be the sole 100% active version before promotion.
- Dedicated manual workflow defaults to READ_ONLY. PROMOTE_REVIEWED_313 uses the exact staged candidate and existing guarded 0/5/100 procedure; it checks source identity, bindings, static assets and all 46 catalog entries. Bounded rollback on failed canary/full checks; no new uploads or source searches.
- Static/catalog checks establish deployment integrity, not BT4G RSS availability. The latter remains untested from Cloudflare. Do not retry denied requests or switch proxies. BTDigg remains hidden in PWA; no Rock64 changes.
