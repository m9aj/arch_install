---
name: github-pilot
description: >
  Manage GitHub repositories for account `m9aj` via the scoped Personal Access Token on
  `media.remote` (`~/Projects/API Tokens/.github_token`): create private repos, switch repository
  visibility, audit public/private status, and push local app repos safely without storing tokens
  in `.git/config`.
---

# GitHub Pilot Skill

Use this skill whenever creating repositories, auditing/changing repository visibility, or pushing
projects on `media.remote` (`~/Projects/apps/*`) or locally to GitHub (`m9aj`).

---

## 1. Credentials & Security Rules

- **Token Location:** `~/Projects/API Tokens/.github_token` on `media.remote` (`chmod 600`).
- **GitHub Account:** `m9aj`
- **NEVER** print the token to stdout/logs, and **NEVER** embed the token inside `.git/config` remote URLs (`https://token@github.com/...`). Always pass it via an `Authorization: Bearer` header for API calls or a one-shot `git -c http.extraHeader="Authorization: Basic ..."` flag for `git push`.

---

## 2. Visibility Policy

- **Default for all new repositories:** **`"private": true`**.
- **Public exceptions (required for unattended Arch ISO installation):**
  - `m9aj/arch_install`
  - `m9aj/Renovatio`
- Keep all server, homelab, work, medical, and personal app repositories **Private**.

---

## 3. Common Operations (via `ssh -o BatchMode=yes media.remote`)

### List / Audit Repositories
```python
import json, urllib.request
from pathlib import Path

token = (Path.home() / "Projects" / "API Tokens" / ".github_token").read_text().strip()
req = urllib.request.Request(
    "https://api.github.com/user/repos?per_page=100&affiliation=owner",
    headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
)
with urllib.request.urlopen(req, timeout=15) as r:
    for rp in json.loads(r.read().decode()):
        print("PRIVATE" if rp["private"] else "PUBLIC ", rp["full_name"])
```

### Create a New Private Repo & Push an App
1. Ensure `.gitignore` excludes runtime/secret files:
   `__pycache__/`, `*.pyc`, `*.db`, `*.db-wal`, `*.db-shm`, `.env`, `node_modules/`, `*.key`, `*.pem`.
2. Create the private repo via `POST /user/repos` (`{"name": "<repo>", "private": true}`).
3. Initialize git (`git init -b main`), commit, add clean remote `https://github.com/m9aj/<repo>.git`, and push:
   ```python
   import base64, subprocess
   b64 = base64.b64encode(f"x-access-token:{token}".encode()).decode()
   subprocess.run(
       ["git", "-c", f"http.extraHeader=Authorization: Basic {b64}", "push", "-u", "origin", "main"],
       cwd=app_dir,
       check=True,
   )
   ```

### Switch Repository Visibility
`PATCH /repos/m9aj/<repo>` with `{"private": true}` (or `false`).
