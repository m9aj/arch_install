---
name: cloudflare-pilot
description: >
  Manage Cloudflare DNS, SSL/TLS settings, WAF geoblocking/firewall rules, and rate limiting
  for `moganti.us` via the scoped API token on `media.remote`.
---

# Cloudflare Pilot Skill (`moganti.us`)

This skill documents the Cloudflare Free-plan configuration for `moganti.us` and how to manage DNS records and security rules via the Cloudflare v4 API.

---

## 1. API Token & Access

- **Token Location (on `media.remote`):** `~/Projects/API Tokens/.cloudflare_api_token` (`chmod 600` inside `chmod 700` folder — never print token contents).
- **Zone Scope:** `moganti.us`
- **Permissions:** `Zone: Read`, `DNS: Edit`, `Zone Settings: Edit`, `Zone WAF: Edit`, `Firewall Services: Edit`, `Analytics: Read`.
- **Execution:** Run API scripts over SSH on `media.remote` reading `Path.home() / "Projects/API Tokens/.cloudflare_api_token"`.

---

## 2. Dual Traffic Architecture

- **Proxied via Cloudflare Tunnel (`proxied=True`):**
  `abs.moganti.us`, `comics.moganti.us`, `immich.moganti.us`, `music.moganti.us`, `stash.moganti.us` → CNAME `0ceb582a-4f15-45db-9015-2b9113dbd0aa.cfargotunnel.com`.
  - **Covered by Cloudflare WAF & Rate Limiting.**
  - Subject to Cloudflare Free-plan **100 MB** single HTTP upload limit.
- **DNS-Only to Pangolin VPS (`proxied=False`):**
  `moganti.us` and `*.moganti.us` → `A 66.212.18.202`.
  - **Bypasses Cloudflare WAF** (Free plan cannot proxy `*` wildcards); geoblocking/SSO for these is enforced in **Pangolin**.
- **Email DNS (`proxied=False`):** ProtonMail MX, SPF, DKIM (`protonmail._domainkey`, `2`, `3`), and DMARC (`p=quarantine`).

---

## 3. Active Security Settings & Rules

- **Zone Settings:** `ssl = full`, `always_use_https = on`, `min_tls_version = 1.2`, `tls_1_3 = on`, `http3 = on`, `browser_check = on`, `HSTS` enabled.
- **WAF Custom Ruleset (`http_request_firewall_custom` — `Homelab Security Rules`):**
  1. `block`: `(not ip.geoip.country in {"US" "IN"})` — Allow US & India only.
  2. `block`: `/.env`, `/.git`, `wp-login.php`, `wp-admin`, `xmlrpc.php`, `phpmyadmin` probes.
  3. `managed_challenge`: `(cf.threat_score gt 10)`.
- **Rate Limiting (`http_ratelimit` — `Auth Rate Limit`):**
  - `block` on `/login`, `/auth`, `/api/auth` when > `30` requests per `10s` per IP (`characteristics: ["cf.colo.id", "ip.src"]`, `mitigation_timeout: 10` — Free-tier max 1 rule).

---

## 4. Common Operations (`https://api.cloudflare.com/client/v4`)

- **Lookup Zone ID:** `GET /zones?name=moganti.us`
- **List / Add DNS Records:**
  - `GET /zones/{zid}/dns_records?per_page=100`
  - `POST /zones/{zid}/dns_records` with `{"type": "A"|"CNAME", "name": "sub.moganti.us", "content": "...", "proxied": true|false, "ttl": 1}`
  - Note: Adding a dedicated `proxied=true` subdomain bypasses the `*.moganti.us` wildcard and routes through Cloudflare WAF.
- **Update WAF Custom Ruleset:**
  - `GET /zones/{zid}/rulesets/phases/http_request_firewall_custom/entrypoint`
  - `PUT /zones/{zid}/rulesets/phases/http_request_firewall_custom/entrypoint` (replaces the ruleset's `rules` array—always read existing rules first so none are dropped).
