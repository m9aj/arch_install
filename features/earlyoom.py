# features/earlyoom.py
# Configures earlyoom to kill runaway processes before RAM/zram exhaustion freezes the desktop.

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.shell import run
from core.logger import logger

PACMAN_PACKAGES = ["earlyoom"]
AUR_PACKAGES = []
SERVICES = ["earlyoom"]


def configure(config, feature):
    cfg = feature.get("config", {})
    min_mem_percent = cfg.get("min_mem_percent", 10)
    min_swap_percent = cfg.get("min_swap_percent", 10)
    avoid = cfg.get("avoid", "(^|/)(Hyprland|gnome-shell|systemd|sshd|kitty)$")
    prefer = cfg.get("prefer", "(^|/)(firefox|Web Content|Isolated Web Co|chromium|electron|cc1plus|rustc|ld)$")

    args = f"-r 60 -m {min_mem_percent} -s {min_swap_percent} --avoid '{avoid}' --prefer '{prefer}'"
    content = f'EARLYOOM_ARGS="{args}"\n'

    logger.info("[earlyoom] Writing /etc/default/earlyoom")
    run("sudo tee /etc/default/earlyoom > /dev/null", input_data=content, log_cmd=False)

    logger.info("[earlyoom] Enabling and starting earlyoom service")
    run("sudo systemctl enable --now earlyoom")
    run("sudo systemctl restart earlyoom", check=False)
