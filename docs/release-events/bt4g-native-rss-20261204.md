# BT4G native RSS adapter, 2026-12-04

- Owner verified BT4G public search in the mobile browser: 358 results for Ubuntu 24.04. Worker HTML search was refused; exact reason not established.
- Owner opened the advertised RSS link on the same origin. Screenshot demonstrates title, magnet, publication date, size/category/hash description. RSS structure also documented by SearXNG (https://docs.searxng.org/dev/engines/online/bt4g.html). Raw XML bytes not obtained.
- Use only the published RSS reader endpoint on the same origin, with a transparent reader identity. No redirects, retries, cookies, browser impersonation, alternate domains, proxy, challenge handling, or HTML fallback. Real 401/403/429 stay terminal. If automated RSS access is denied, use manual source access or an authorized alternative.
- Preserve all 46 adapters, existing BT4G legacy direct-search/detail URL definitions, PWA BTDigg pause and Rock64 services. RSS seeds/peers unknown (null); never synthesize counts or magnets.
- Offline fixtures use synthetic Ubuntu ISO data. No live source request or availability claim. Cloudflare acceptance and iPhone validation pending.
