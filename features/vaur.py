# features/vaur.py
# Configures paru (or yay) to use VAUR (Verified AUR) mirror for AI-screened PKGBUILDs.

import os
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.logger import logger
from core.shell import run

PACMAN_PACKAGES = []
AUR_PACKAGES = []
SERVICES = []

DEFAULT_VAUR_URL = "https://vaur.butterfly.so"


def _resolve_home(config):
    user = config.get("system", {}).get("username")
    if user:
        candidate = Path(f"/home/{user}")
        if candidate.is_dir():
            return candidate
    return Path.home()


def _configure_paru(home: Path, url: str) -> None:
    conf_path = home / ".config" / "paru" / "paru.conf"
    conf_path.parent.mkdir(parents=True, exist_ok=True)
    line = f"AurUrl = {url}"

    if not conf_path.is_file():
        conf_path.write_text(f"[options]\n{line}\n", encoding="utf-8")
        return

    text = conf_path.read_text(encoding="utf-8")
    if re.search(r"^\s*AurUrl\s*=", text, flags=re.MULTILINE):
        text = re.sub(r"^\s*AurUrl\s*=.*$", line, text, flags=re.MULTILINE)
    elif re.search(r"^\s*\[options\]\s*$", text, flags=re.MULTILINE):
        text = re.sub(r"(^\s*\[options\]\s*$)", rf"\1\n{line}", text, count=1, flags=re.MULTILINE)
    else:
        text = f"[options]\n{line}\n\n" + text

    conf_path.write_text(text, encoding="utf-8")


def configure(config, feature):
    cfg = feature.get("config", {})
    url = str(cfg.get("url") or DEFAULT_VAUR_URL).strip().rstrip("/")
    helper = config.get("machine_specific", {}).get("aur_helper", "paru")

    if helper == "yay":
        q_url = shlex.quote(url)
        q_rpc = shlex.quote(f"{url}/rpc")
        logger.info(f"[vaur] Configuring yay aururl/aurrpcurl = {url}")
        run(f"yay --aururl {q_url} --aurrpcurl {q_rpc} --save")
        return

    if helper == "paru":
        home = _resolve_home(config)
        logger.info(f"[vaur] Configuring paru AurUrl = {url}")
        _configure_paru(home, url)
        return

    logger.info(f"[vaur] Unsupported or disabled aur_helper '{helper}', skipping")
