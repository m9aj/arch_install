---
name: hermes-pilot
description: >
  Manage, configure, and troubleshoot the Hermes AI Agent container (`hermes`) on `media.remote`,
  including `/opt/data/scripts/` CLI helpers, `/opt/data/skills/homelab/` skills, `SOUL.md`,
  `hermes cron` scheduled Telegram jobs, and the host `hermes-health-collector` systemd timer.
---

# Hermes Pilot Skill

This skill documents the **Hermes AI Agent** deployment on `media.local` / `media.remote` (`~/Projects/server/assets/quadlets/hermes.container`), its connected homelab tools, and its scheduled Telegram jobs.

---

## 1. Container & Host Layout

- **Quadlet:** `~/Projects/server/assets/quadlets/hermes.container`
- **Network:** `frontend.network` (communicates with `ollama`, `tududi`, `radicale`, `document-vault` over internal Podman DNS)
- **Data Volume:** `/mnt/containers/data/hermes:/opt/data:Z`
- **Health Snapshot Volume:** `/mnt/containers/data/hermes-health:/opt/health:ro`
- **Environment & Secrets:**
  - `TUDUDI_URL=http://tududi:3002` + `tududi_user_email`, `tududi_user_password`
  - `RADICALE_URL=http://radicale:5232` + `radicale_user`, `radicale_password`
  - `DOCUMENT_VAULT_URL=http://document-vault:8000` (read-only)
  - `HA_URL=https://ha.moganti.us` + `ha_token`
- **Telegram Delivery Target:** `telegram:8973851741` (Timezone: `America/Los_Angeles`)

---

## 2. Host Health Collector (`media.remote`)

Hermes never gets direct Podman socket or host SSH access. Instead, a host-side user timer collects a read-only snapshot every 10 minutes:

- **Script:** `~/.local/bin/hermes-health-collector.py`
- **Systemd Units:** `~/.config/systemd/user/hermes-health-collector.service` & `.timer`
- **Output:** `/mnt/containers/data/hermes-health/latest.json` (mounted at `/opt/health/latest.json` inside `hermes`)
- **Collected Data:** Failed `systemctl --user` units, `podman ps -a` states, disk usage (`/`, `/mnt/containers`, `/mnt/Personal`, `/mnt/Valkyrie` — alert `>= 85%`), memory/load, Scrutiny SMART (`http://127.0.0.1:8082/api/summary`), 24h `journalctl --user -p err`, and `~/.local/state/podman-server/update.log` tail.

---

## 3. CLI Helpers (`/opt/data/scripts/`) & Skills (`/opt/data/skills/homelab/`)

| Skill | CLI Script | Capabilities |
| :--- | :--- | :--- |
| `tududi` | `/opt/data/scripts/tududi_cli.py` | `list [--status active\|completed\|all]`, `add --name ... [--due YYYY-MM-DD] [--priority 0\|1\|2] [--note ...]`, `complete <uid>` |
| `calendar` | `/opt/data/scripts/calendar_cli.py` | `calendars`, `list [--days 7]`, `add --summary ... --start YYYY-MM-DDTHH:MM [--end ...] [--location ...]` |
| `document-vault` | `/opt/data/scripts/docs_cli.py` | **Read-only:** `stats`, `search "<query>"`, `expiring [--days 60]`, `get <doc_id>` |
| `server-health` | `/opt/data/scripts/health_cli.py` | **Read-only:** `summary`, `alerts`, `updates`, `full` |
| `homeassistant` | `/opt/data/scripts/ha_cli.py` | `ping`, `states [--domain ...]`, `call <domain> <service>`, `automations`, `create-automation`, `delete-automation` |

- **`/opt/data/SOUL.md`:** Includes `## Homelab Tools` instructing Hermes to ALWAYS use `tududi_cli.py` for user tasks/to-dos (never its internal `todo_list` scratchpad).

---

## 4. Scheduled Cron Jobs (`hermes cron list`)

1. **`server-health-watch`** (`every 60m`, `--monitor-script health_gate.sh`, skills: `server-health`, `tududi`):
   - `health_gate.sh` runs `health_cli.py alerts || true` and **always exits `0`** so Hermes only wakes up when stdout changes from `OK: No alerts` to `ALERT: ...`.
2. **`daily-morning-briefing`** (`0 8 * * *`, skills: `calendar`, `tududi`, `server-health`):
   - 8:00 AM daily summary of upcoming calendar events, active/due Tududi tasks, and 1-line server health.
3. **`weekly-document-expiry`** (`0 9 * * 1`, skills: `document-vault`, `tududi`):
   - Monday 9:00 AM check for documents expiring within 60 days.

---

## 5. Operational Gotchas

- **Permissions:** Always run `podman exec hermes chown -R hermes:hermes /opt/data/skills/homelab /opt/data/scripts` after editing files inside `hermes`.
- **Heredocs:** Never pass `-i` to `podman exec` commands that don't read stdin inside a bash heredoc (or `mkdir` will swallow the script body).
- **Reloading:** Restart with `systemctl --user restart hermes` after changing `SOUL.md`, skills, or secrets, and verify with `podman exec hermes hermes skills list`.
- **Cron monitor scripts:** `--monitor-script` paths must be relative to `/opt/data/scripts/` (e.g. `health_gate.sh`), and non-zero exit codes trigger `Cron Failure Incidents` (`hermes cron incidents`).
