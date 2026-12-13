---
name: media-server-pilot
description: >
  Manage, add, remove, and troubleshoot self-hosted services and containerized projects on the
  home media server. Use this skill when managing server containers, Podman quadlets,
  media.local, media.remote, ~/Projects/server, ~/Projects/projects, Homepage dashboard
  (services.yaml), or Pangolin reverse proxy (*.moganti.us, ssh pangolin) via SSH.
---

# Media Server Pilot Skill

This skill guides the AI assistant in managing Podman quadlet services, custom container projects,
Homepage dashboard entries, Pangolin reverse proxy routes, and infrastructure scripts on the home
media server (`media.local` / `media.remote`) over SSH.

---

## 1. Remote Environment & Connection

All interactions with the server occur over SSH from the client machine:

- **LAN Host:** `media.local` (resolved to `192.168.40.100`)
- **Remote / Off-LAN Host:** `media.remote` (`100.100.1.1` via Tailscale)
- **Pangolin VPS Host:** `pangolin` (`root@66.212.18.202`, configured in `~/.ssh/config`) for external reverse proxy routing (`*.moganti.us`)
- **User:** `ajay`
- **Root Directory:** `~/Projects` (symlinked to `/mnt/Personal/_Ajay/Projects`)
  - **Infrastructure Stack:** `~/Projects/server` (Git repo for Podman quadlets stack)
  - **Custom Projects / Apps:** `~/Projects/projects/<project_name>` and `~/Projects/apps/<app_name>` (Individual app repos/code)
  - **API Tokens (`chmod 700`):** `~/Projects/API Tokens/` (`.cloudflare_api_token`, `.ha_token`, `.pangolin_api_key` — `chmod 600`, never print contents)
  - **Storage Volumes:**
    - App Data: `/mnt/containers/data`
    - Cloud Sync: `/mnt/containers/cloud`
    - Media Drives: `/mnt/containers/media` (`Movies`, `Series`, etc.)

---

## 2. Server Infrastructure Overview (`~/Projects/server`)

The server uses **Podman systemd quadlets** managed by a central python installer (`./install`):

```text
~/Projects/server/
├── assets/
│   ├── quadlets/         # User-level quadlets (*.container, *.volume, *.network)
│   ├── quadlets_root/    # Root-level quadlets (e.g. system services)
│   └── hooks/            # Pre/post deploy scripts (<service>.<pre|post>.py)
├── config/
│   ├── config.yaml       # Master enable/disable toggles and global mount paths
│   ├── secrets.yaml      # Container secret values (synced to podman secret store)
│   └── services/         # Optional service-specific config overrides
├── helpers/
│   ├── install.py        # Quadlet deployment, firewall opening, secret sync
│   └── update.py         # Image pull and container update logic
├── install               # CLI entrypoint: ./install or ./install <service>
└── update                # CLI entrypoint: ./update
```

---

## 3. Workflow: Adding or Deploying a Service

### Step 1: Create the Quadlet Container File
Create the `.container` file under `assets/quadlets/<service_name>.container` on the server.
Web-facing containers routed via Pangolin (`newt`) should attach to `Network=frontend.network` (while root `Network=host` containers are targeted via `host.containers.internal:<port>`):
```ini
[Unit]
Description=<Service Name> Container
After=network-online.target

[Container]
ContainerName=<service_name>
Image=<image_name>:<tag>
PublishPort=<host_port>:<container_port>
Volume=/mnt/containers/data/<service_name>:/config:Z
AutoUpdate=registry
Network=frontend.network

[Service]
Restart=always

[Install]
WantedBy=default.target
```

*Note on remote creation:* Use an SSH heredoc to write the file remotely:
```bash
ssh media.local "cat << 'EOF' > ~/Projects/server/assets/quadlets/<service_name>.container
[Unit]
...
EOF"
```

### Step 2: Register in `config/config.yaml`
Add or enable the service in `~/Projects/server/config/config.yaml`:
```yaml
services:
  <service_name>: { enabled: true }
```

### Step 3: Run the Installer
Run the service installer over SSH:
```bash
ssh media.local "cd ~/Projects/server && ./install <service_name>"
```
The installer automatically:
1. Copies the quadlet to `~/.config/containers/systemd/`
2. Syncs secrets if required
3. Opens firewall ports via `firewall-cmd` based on `PublishPort`
4. Runs `systemctl --user daemon-reload` and starts `<service_name>.service`

### Step 4: Verify Service Health
```bash
ssh media.local "systemctl --user status <service_name> --no-pager"
ssh media.local "podman ps | grep <service_name>"
```

### Step 5: Expose via Pangolin Reverse Proxy (Automatic for Web Services)
Whenever adding a new web service or website (unless explicitly internal-only), automatically register it in Pangolin via SSH to `pangolin` using the local Integration API inside the `pangolin` container (`http://127.0.0.1:3003/v1`) with `Authorization: Bearer $(cat /root/.pangolin_api_key)`.

- **Known IDs:**
  - `orgId`: `aj-homelab`
  - `siteId`: `1` (`Aj-Homelab`, `newt`)
  - `domainId`: `domain1` (`moganti.us`)
- **Security Note:** Never print `/root/.pangolin_api_key` or other secrets to stdout or logs.

1. **Create the HTTP Resource** (`PUT /v1/org/aj-homelab/resource`) and capture `data.resourceId`:
   ```bash
   ssh pangolin 'bash -s' << 'EOF'
   KEY=$(cat /root/.pangolin_api_key)
   podman exec -i pangolin curl -s -X PUT http://127.0.0.1:3003/v1/org/aj-homelab/resource \
     -H "Authorization: Bearer $KEY" \
     -H "Content-Type: application/json" \
     -d '{"name":"<Display Name>","subdomain":"<subdomain>","domainId":"domain1","http":true,"protocol":"tcp"}'
   EOF
   ```
2. **Attach the Target** (`PUT /v1/resource/<resourceId>/target`) using `ip: "<container_name>"` (for `frontend.network` containers) or `"host.containers.internal"` (for root `Network=host` containers):
   ```bash
   ssh pangolin 'bash -s' << 'EOF'
   KEY=$(cat /root/.pangolin_api_key)
   podman exec -i pangolin curl -s -X PUT http://127.0.0.1:3003/v1/resource/<resourceId>/target \
     -H "Authorization: Bearer $KEY" \
     -H "Content-Type: application/json" \
     -d '{"siteId":1,"ip":"<container_name>","port":<container_port>,"method":"http","enabled":true}'
   EOF
   ```
3. **Verify Route:**
   Confirm the resource via `GET /v1/org/aj-homelab/resources` and verify `https://<subdomain>.moganti.us/` responds as expected.
4. **Apply Geoblocking & Trusted IP Rules:**
   - Enable `applyRules: true` (`POST /v1/resource/<resourceId>` with `{"applyRules": true}`).
   - Add US + India geoblocking rules (`PASS COUNTRY US`, `PASS COUNTRY IN`, `DROP COUNTRY_IS_NOT US` — use `PASS`, not `ACCEPT`, so SSO remains active).
   - If SSO is enabled, also add `ACCEPT IP` rules for trusted IPs (`209.30.247.40`, `99.90.212.206`, `49.37.135.79`).

### Step 6: Add to Homepage Dashboard (Automatic for Web Services)
Whenever adding a new web service or website, automatically add it to `/mnt/containers/data/homepage/config/services.yaml` on `media.local` / `media.remote`.

- Choose the appropriate category (`Basic Services`, `Finances`, `Productivity`, `Entertainment`, `Media Server`, `Network`) and follow the existing YAML structure:
  ```yaml
    - <Display Name>:
        icon: <icon>
        href: https://<subdomain>.moganti.us/
        description:
  ```
- **Icons:** Custom icons live in `/mnt/containers/data/homepage/icons/` (referenced as `/icons/<file>.png`), or use Dashboard Icons (`<name>.png`) or Material Design Icons (`mdi-<name>`).
- Homepage hot-reloads `services.yaml` automatically; only run `systemctl --user restart homepage` if a reload does not pick up changes.

---

## 4. Workflow: Removing or Disabling a Service

### Step 1: Disable in Configuration
Edit `~/Projects/server/config/config.yaml` to set `enabled: false`:
```yaml
services:
  <service_name>: { enabled: false }
```

### Step 2: Stop and Mask the Systemd Service
```bash
ssh media.local "systemctl --user stop <service_name>.service"
ssh media.local "systemctl --user disable <service_name>.service"
```

### Step 3: Remove Quadlet Links and Reload
```bash
ssh media.local "rm -f ~/.config/containers/systemd/<service_name>.*"
ssh media.local "systemctl --user daemon-reload"
```

### Step 4: Clean Up Homepage & Pangolin
- Remove the service entry from `/mnt/containers/data/homepage/config/services.yaml`.
- If the service was exposed via Pangolin, delete the resource via `DELETE /v1/resource/<resourceId>`:
  ```bash
  ssh pangolin 'bash -s' << 'EOF'
  KEY=$(cat /root/.pangolin_api_key)
  podman exec -i pangolin curl -s -X DELETE http://127.0.0.1:3003/v1/resource/<resourceId> \
    -H "Authorization: Bearer $KEY"
  EOF
  ```

---

## 5. Workflow: Managing Custom Projects (`~/Projects/projects` & `~/Projects/apps`)

Projects in `~/Projects/projects/` (e.g. `census_calc`, `gemma_chat`, `medical_records`, `resident_schedule`) and `~/Projects/apps/` (e.g. `game_tracker`) contain custom code and `Containerfile`s.

1. **Inspect / Edit Project Code:**
   Access the project directory over SSH:
   ```bash
   ssh media.local "cd ~/Projects/projects/<project_name> && git status"
   ```
2. **Build Local Container Image:**
   ```bash
   ssh media.local "cd ~/Projects/projects/<project_name> && podman build -t localhost/<project_name>:latest ."
   ```
3. **Connect to Quadlet:**
   Ensure `assets/quadlets/<project_name>.container` references `Image=localhost/<project_name>:latest` (and `Network=frontend.network` if exposed via Pangolin).
4. **Deploy:**
   ```bash
   ssh media.local "cd ~/Projects/server && ./install <project_name>"
   ```
5. **If New Web App:** Follow **Step 5** and **Step 6** in Section 3 to expose it on Pangolin (`*.moganti.us`) and add it to Homepage (`services.yaml`).

---

## 6. Inspection & Debugging Reference

| Task | Remote Command |
| :--- | :--- |
| **List Running Containers** | `ssh media.local "podman ps"` |
| **Inspect Service Logs** | `ssh media.local "journalctl --user -u <service> -n 100 --no-pager"` |
| **Inspect Container Logs** | `ssh media.local "podman logs --tail 50 <service>"` |
| **Restart Service** | `ssh media.local "systemctl --user restart <service>"` |
| **Check Firewall Ports** | `ssh media.local "sudo firewall-cmd --list-ports"` |
| **Check Disk Storage** | `ssh media.local "df -h /mnt/containers /mnt/Personal"` |
| **Inspect Homepage Config** | `ssh media.local "cat /mnt/containers/data/homepage/config/services.yaml"` |
| **List Pangolin Resources** | `ssh pangolin 'KEY=$(cat /root/.pangolin_api_key); podman exec -i pangolin curl -s -H "Authorization: Bearer $KEY" http://127.0.0.1:3003/v1/org/aj-homelab/resources'` |
