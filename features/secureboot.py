# features/secureboot.py
# Configures UEFI Secure Boot via sbctl and optional TPM2 LUKS2 auto-unlock.

import json
import os
import shlex
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.disk import get_root_partition, is_root_encrypted
from core.kernel import rebuild_uki, uki_filename
from core.logger import logger
from core.shell import run

PACMAN_PACKAGES = ["sbctl", "tpm2-tss", "tpm2-tools"]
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

    cfg = feature.get("config", {})
    want_tpm2 = cfg.get("tpm2_unlock", False) and is_root_encrypted(config)
    if want_tpm2:
        init = config.get("boot", {}).get("init", "mkinitcpio")
        if init == "dracut":
            logger.info("[secureboot] Ensuring dracut includes tpm2-tss module")
            run(
                "sudo tee /etc/dracut.conf.d/tpm2.conf >/dev/null",
                input_data='add_dracutmodules+=" tpm2-tss "\n',
                check=False,
            )
        logger.info(f"[secureboot] Rebuilding UKI ({init}) with TPM2 support before signing")
        rebuild_uki(config)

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

    if want_tpm2:
        if not os.path.exists("/dev/tpmrm0"):
            logger.warning("[secureboot] /dev/tpmrm0 not found; skipping TPM2 LUKS enrollment")
            return
        root_part = get_root_partition(config)
        pcrs = str(cfg.get("tpm2_pcrs", "7"))
        res = run(f"sudo systemd-cryptenroll {shlex.quote(root_part)}", check=False)
        has_tpm2 = "tpm2" in (res.stdout or "").lower()
        wipe_flag = "--wipe-slot=tpm2 " if has_tpm2 else ""
        action = "Re-sealing" if has_tpm2 else "Enrolling"
        logger.info(f"[secureboot] {action} TPM2 (PCR {pcrs}) on {root_part}")
        run(
            f"sudo systemd-cryptenroll {wipe_flag}--tpm2-device=auto --tpm2-pcrs={shlex.quote(pcrs)} "
            f"{shlex.quote(root_part)}",
            check=False,
            interactive=True,
        )
        if not secure_boot:
            logger.warning(
                "[secureboot] Secure Boot is currently disabled. After enabling Secure Boot in BIOS, "
                "re-run: ./arch-install feature secureboot (to re-seal TPM2 to the new PCR 7 value)."
            )
