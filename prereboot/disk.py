# preinstall/disk.py

import os
from core.shell import run, confirm
from core.disk import (
    get_partition,
    get_root_partition,
    is_root_encrypted,
    get_luks_name,
    get_root_fs_device,
)
from core.logger import logger

# ------------------------
# Main
# ------------------------

def clean_root(config):
    run("umount -R /mnt || true")
    root_mode = config["root"]["mode"]

    if is_root_encrypted(config):
        luks_name = get_luks_name(config)
        root_part = get_root_partition(config)
        if root_mode == "format":
            logger.info(f"Formatting encrypted LUKS2 root filesystem ({luks_name})")
            run(f"cryptsetup close {luks_name} 2>/dev/null || true", check=False)
            confirm(f"This will DELETE all data on {root_part} and create a new LUKS2 container")
            run(f"cryptsetup luksFormat -q --type luks2 --pbkdf argon2id {root_part}", interactive=True)
            run(f"cryptsetup open {root_part} {luks_name}", interactive=True)
            run(f"mkfs.btrfs -f -L {config['arch']['label']} /dev/mapper/{luks_name}")
        elif root_mode == "reuse":
            logger.info(f"Reusing encrypted LUKS2 root filesystem ({luks_name}) with subvolume control")
            if not os.path.exists(f"/dev/mapper/{luks_name}"):
                run(f"cryptsetup open {root_part} {luks_name}", interactive=True)
    else:
        if root_mode == "format":
            logger.info("Formatting root filesystem")
            reformat_root(config)
        elif root_mode == "reuse":
            logger.info("Reusing root filesystem with subvolume control")

    handle_root_subvolumes(config)

def mount_tree(config):
    mount_subvolumes(config)
    mount_efi(config)
    clean_efi(config)

# ------------------------
# Format Root
# ------------------------

def reformat_root(config):
    root_part = get_root_partition(config)
    root_label = config["arch"]["label"]
    confirm(f"This will DELETE all data on {root_part}")

    run(f"mkfs.btrfs -f -L {root_label} {root_part}")

# ------------------------
# Subvolume handling
# ------------------------

def handle_root_subvolumes(config):
    root_dev = get_root_fs_device(config)
    subvols = config["root"].get("subvolumes", [])
    
    run(f"mount -o subvolid=5 {root_dev} /mnt")

    try:
        for sv in subvols:
            name = sv["name"]
            reuse_val = sv.get("reuse", "yes")
            path = f"/mnt/{name}"

            # Treat False or "no" as 'don't reuse' (clean contents)
            should_reuse = True
            if isinstance(reuse_val, bool):
                should_reuse = reuse_val
            elif str(reuse_val).lower() == "no":
                should_reuse = False

            # If subvolume exists and should NOT be reused, delete it atomically
            if os.path.exists(path) and not should_reuse:
                logger.info(f"Deleting non-reused subvolume {name}")
                res = run(f"btrfs subvolume delete --recursive {path}", check=False)
                if res.returncode != 0:
                    res = run(f"btrfs subvolume delete {path}", check=False)
                if res.returncode != 0 and os.path.exists(path):
                    logger.warning(f"btrfs subvolume delete failed for {path}, falling back to content cleanup...")
                    run(f"find {path} -mindepth 1 -delete", check=False)

            # Ensure subvolume exists
            if not os.path.exists(path):
                logger.info(f"Creating subvolume {name}")
                run(f"btrfs subvolume create {path}")

            # Disable CoW for log subvolumes (@var / @var_log)
            if name in ("@var", "@var_log"):
                logger.info(f"Disabling CoW for subvolume {name}")
                run(f"chattr +C {path}")
    finally:
        run("umount -R /mnt || true")

# ------------------------
# Mount root and subvolumes
# ------------------------

def mount_subvolumes(config):
    subvols = config["root"]["subvolumes"]
    mount_ops = config["disk"].get("mount_ops_ssd", "")
    root_dev = get_root_fs_device(config)

    # Sort subvolumes by mount point path length (shortest first) so parent
    # mounts (e.g. /) are mounted before nested child mounts (e.g. /home, /var, /var/log).
    sorted_subvols = sorted(
        [sv for sv in subvols if sv.get("mount")],
        key=lambda s: len(s["mount"])
    )

    for sv in sorted_subvols:
        name = sv["name"]
        mount_point = sv["mount"]

        target = f"/mnt{mount_point}"
        os.makedirs(target, exist_ok=True)

        opts = f"subvol={name}"
        if mount_ops:
            opts = f"{opts},{mount_ops}"

        run(f"mount -o {opts} {root_dev} {target}")

# ------------------------
# Mount and clean EFI partition
# ------------------------

def mount_efi(config):
    disk = config["disk"]
    device = get_partition(disk["disk_by_id"], disk["boot_part"])
    mount_path = "/efi"
    mountpoint = f"/mnt{mount_path}"

    logger.info(f"Mounting EFI: {device} → {mountpoint}")
    os.makedirs(mountpoint, exist_ok=True)
    run(f"mount {device} {mountpoint}")

def clean_efi(config):
    disk = config["disk"]
    mount_path = "/efi"
    mountpoint = f"/mnt{mount_path}"

    # We always clean old kernels/initramfs and bootloader files from /boot 
    # since the EFI partition itself is never formatted.
    logger.info(f"Cleaning old boot files in {mountpoint}")
    
    # Files
    run(f"rm -f {mountpoint}/vmlinuz-*")
    run(f"rm -f {mountpoint}/*.img")
    
    # Folders
    run(f"rm -rf {mountpoint}/loader")
    run(f"rm -rf {mountpoint}/EFI/BOOT")
    run(f"rm -rf {mountpoint}/EFI/Linux")
    run(f"rm -rf {mountpoint}/EFI/systemd")
    run(f"rm -rf {mountpoint}/EFI/refind")
    run(f"rm -f {mountpoint}/refind_linux.conf")
