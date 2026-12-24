# features/secureboot.py
# Configures UEFI Secure Boot via sbctl and optional TPM2 LUKS2 auto-unlock.

import json
import os
import shlex
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.disk import get_root_partition, is_root_encrypted
from core.kernel import uki_filename
from core.logger import logger
from core.shell import run

PACMAN_PACKAGES = ["sbctl"]
AUR_PACKAGES = []
SERVICES = []


def _get_sbctl_status():
    res = run("sudo sbctl status --json", check=False)
    if res.returncode != 0 or not res.stdout.strip():
        return {}
    try:
        return json.loads(res.stdout)
    except Exception:
        return {}


def configure(config, feature):
    status = _get_sbctl_status()
    installed = bool(status.get("installed", False))
    setup_mode = bool(status.get("setup_mode", False))
    secure_boot = bool(status.get("secure_boot", False))

    if not installed:
        logger.info("[secureboot] Creating Secure Boot keys with sbctl")
        run("sudo sbctl create-keys", check=False)

    if setup_mode and not installed:
        logger.info("[secureboot] Enrolling Secure Boot keys (including Microsoft certs)")
        run("sudo sbctl enroll-keys --microsoft", check=False)
    elif not secure_boot and not installed:
        logger.warning(
            "[secureboot] UEFI Setup Mode is not active; enable Setup Mode in BIOS "
            "and re-run: ./arch-install feature secureboot"
        )

    uki_name = uki_filename(config)
    candidates = [
        f"/efi/EFI/Linux/{uki_name}",
        "/efi/EFI/limine/BOOTX64.EFI",
        "/efi/EFI/BOOT/BOOTX64.EFI",
        "/efi/EFI/systemd/systemd-bootx64.efi",
    ]
    for path in candidates:
        if os.path.exists(path):
            logger.info(f"[secureboot] Signing {path}")
            run(f"sudo sbctl sign -s {shlex.quote(path)}", check=False)

    cfg = feature.get("config", {})
    if cfg.get("tpm2_unlock", False) and is_root_encrypted(config):
        if not os.path.exists("/dev/tpmrm0"):
            logger.warning("[secureboot] /dev/tpmrm0 not found; skipping TPM2 LUKS enrollment")
            return
        root_part = get_root_partition(config)
        pcrs = str(cfg.get("tpm2_pcrs", "7"))
        res = run(f"sudo systemd-cryptenroll {shlex.quote(root_part)}", check=False)
        if "tpm2" in (res.stdout or "").lower():
            logger.info(f"[secureboot] TPM2 already enrolled on {root_part}")
        else:
            logger.info(f"[secureboot] Enrolling TPM2 (PCR {pcrs}) on {root_part}")
            run(
                f"sudo systemd-cryptenroll --tpm2-device=auto --tpm2-pcrs={shlex.quote(pcrs)} "
                f"{shlex.quote(root_part)}",
                check=False,
                interactive=True,
            )
