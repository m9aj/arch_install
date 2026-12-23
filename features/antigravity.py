# features/antigravity.py
# Installs Antigravity CLI via the official installer script.
# Phase: postboot (after first reboot).

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.shell import run
from core.logger import logger

PACMAN_PACKAGES = ["curl"]


def configure(config, feature):
    logger.info("[antigravity] Installing Antigravity CLI")

    import tempfile
    import shutil

    temp_dir = tempfile.mkdtemp(prefix="antigravity-install-")
    script_path = os.path.join(temp_dir, "install.sh")
    try:
        # Download the official installer script
        run(f"curl -fsSL https://antigravity.google/cli/install.sh -o {script_path}")

        logger.info("[antigravity] Patching installer script to skip shell profile PATH modification")
        with open(script_path, "r") as f:
            content = f.read()
        # Replace the installer's native agy install calls with --skip-path
        content = content.replace('"$BINARY_PATH" install', '"$BINARY_PATH" install --skip-path')
        with open(script_path, "w") as f:
            f.write(content)

        # Run the installer script
        run(f"bash {script_path}")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    mode = feature.get("mode", "client")
    deploy_skills(config, mode=mode)

    user = config["system"]["username"]
    if mode == "server":
        logger.info(f"[antigravity] Server mode: skipping desktop entry and enabling linger for {user}")
        run(f"sudo loginctl enable-linger {user}", check=False)
    else:
        deploy_desktop_entry(config)


def deploy_skills(config, mode="client"):
    user = config["system"]["username"]
    home = f"/home/{user}"
    from core.config import PROJECT_ROOT
    skills_root = os.path.join(PROJECT_ROOT, "assets", "gemini", "skills")
    if not os.path.exists(skills_root):
        return

    source_dirs = [
        os.path.join(skills_root, "common"),
        os.path.join(skills_root, mode),
    ]

    dest_dirs = [
        os.path.join(home, ".gemini", "config", "skills"),
        os.path.join(home, ".gemini", "antigravity-cli", "skills"),
    ]

    import shutil
    for d in dest_dirs:
        os.makedirs(d, exist_ok=True)
        # Clean up stale symlinks pointing into assets/gemini/skills/
        for existing in os.listdir(d):
            target = os.path.join(d, existing)
            if os.path.islink(target):
                link_dest = os.readlink(target)
                if os.path.abspath(os.path.join(d, link_dest)).startswith(os.path.abspath(skills_root) + os.sep):
                    os.unlink(target)

        for skills_src in source_dirs:
            if not os.path.isdir(skills_src):
                continue
            for skill_name in sorted(os.listdir(skills_src)):
                src_dir = os.path.join(skills_src, skill_name)
                if os.path.isdir(src_dir):
                    target = os.path.join(d, skill_name)
                    if os.path.islink(target) or os.path.exists(target):
                        if os.path.islink(target) or os.path.isfile(target):
                            os.unlink(target)
                        else:
                            shutil.rmtree(target)
                    os.symlink(src_dir, target)
                    logger.info(f"[antigravity] Linked skill {skill_name} ({mode}) -> {target}")

    # Deploy global GEMINI.md rule (server uses GEMINI.server.md if present)
    rule_name = "GEMINI.server.md" if mode == "server" else "GEMINI.md"
    rule_src = os.path.join(PROJECT_ROOT, "assets", "gemini", rule_name)
    if not os.path.exists(rule_src):
        rule_src = os.path.join(PROJECT_ROOT, "assets", "gemini", "GEMINI.md")

    if os.path.exists(rule_src):
        for rule_dst in (
            os.path.join(home, ".gemini", "config", "GEMINI.md"),
            os.path.join(home, ".gemini", "GEMINI.md"),
        ):
            os.makedirs(os.path.dirname(rule_dst), exist_ok=True)
            if os.path.islink(rule_dst) or os.path.exists(rule_dst):
                os.unlink(rule_dst)
            os.symlink(rule_src, rule_dst)
            logger.info(f"[antigravity] Linked rule {os.path.basename(rule_src)} -> {rule_dst}")

    run(f"sudo chown -R {user}:{user} '{home}/.gemini'", check=False)


def deploy_desktop_entry(config):
    """Install the Gemini desktop launcher and icon for the configured user."""
    user = config["system"]["username"]
    home = f"/home/{user}"
    from core.config import PROJECT_ROOT
    import shutil

    # 1. Install icon into hicolor so it works under any icon theme (e.g. Adwaita)
    icon_src = os.path.join(PROJECT_ROOT, "assets", "gemini", "gemini.svg")
    icon_dir = os.path.join(home, ".local", "share", "icons", "hicolor", "scalable", "apps")
    if os.path.exists(icon_src):
        os.makedirs(icon_dir, exist_ok=True)
        shutil.copy(icon_src, os.path.join(icon_dir, "gemini.svg"))
        logger.info(f"[antigravity] Installed icon -> {icon_dir}/gemini.svg")

    # 2. Write desktop entry
    apps_dir = os.path.join(home, ".local", "share", "applications")
    os.makedirs(apps_dir, exist_ok=True)
    desktop_path = os.path.join(apps_dir, "gemini.desktop")
    desktop_content = f"""[Desktop Entry]
Version=1.0
Type=Application
Name=Gemini
GenericName=AI Assistant
Comment=Launch Gemini (Antigravity CLI)
Exec=/usr/bin/kitty --class gemini --title Gemini /bin/zsh -ic "exec {home}/.local/bin/agy"
Icon=gemini
Path={home}
Terminal=false
StartupNotify=true
StartupWMClass=gemini
Categories=Development;Utility;
Keywords=gemini;ai;agy;antigravity;assistant;
"""
    with open(desktop_path, "w", encoding="utf-8") as f:
        f.write(desktop_content)
    logger.info(f"[antigravity] Installed desktop entry -> {desktop_path}")

    run(f"update-desktop-database '{apps_dir}'", check=False)
