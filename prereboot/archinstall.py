# preinstall/archinstall.py

from core.shell import run, chroot
from core.disk import get_partition, is_root_encrypted
from core.resolver import resolve_system
from core.logger import logger
import os
import re
import shlex

# ------------------------
# Pacstrap Core
# ------------------------

def install_core(config):
    logger.info("Running pacstrap")
    system = resolve_system(config)
    core_pkgs = system.get("core", [])
    run(f"pacstrap -K /mnt {' '.join(core_pkgs)} --overwrite '*'")

# ------------------------
# Generate Fstab
# ------------------------

def generate_fstab(config):
    logger.info("Generating fstab")
    run("mkdir -p /mnt/etc")
    run("genfstab -U /mnt > /mnt/etc/fstab")
    # Append custom mounts
    add_custom_fstab_entries(config)

def add_custom_fstab_entries(config):
    fstab_path = "/mnt/etc/fstab"
    disk_cfg = config.get("disk", {})
    entries = []
    
    # Additional Disks
    mounts = config.get("additional_mounts", [])
    if mounts:
        entries.append("")
        entries.append("# Additional Disks")

        type_map = {
            "ssd": "mount_ops_ssd",
            "hdd": "mount_ops_hdd"
        }

        for m in mounts:
            base = m.get("disk_by_id")
            if not base: continue
            
            device = get_partition(base, m.get("part"))
            mountpoint = m["mountpoint"]
            disk_type = m.get("type", "ssd")
            
            # Resolve UUID for the device
            uuid_res = run(f"blkid -s UUID -o value {device}", check=False)
            dev_uuid = uuid_res.stdout.strip() if uuid_res.returncode == 0 else ""

            if m.get("encryption"):
                luks_name = str(m.get("luks_name") or f"crypt{m['name']}").strip()
                keyfile_rel = f"/etc/cryptkeys/{luks_name}.key"
                keyfile_mnt = f"/mnt{keyfile_rel}"

                if is_root_encrypted(config):
                    os.makedirs("/mnt/etc/cryptkeys", mode=0o700, exist_ok=True)
                    if not os.path.exists(keyfile_mnt):
                        logger.info(f"Generating LUKS keyfile for {luks_name} at {keyfile_rel}")
                        with open(keyfile_mnt, "wb") as kf:
                            kf.write(os.urandom(64))
                        os.chmod(keyfile_mnt, 0o400)
                        logger.info(f"Enrolling keyfile onto {device} (enter passphrase for {luks_name})")
                        run(f"cryptsetup luksAddKey {shlex.quote(device)} {shlex.quote(keyfile_mnt)}", interactive=True)
                    crypttab_key = keyfile_rel
                else:
                    crypttab_key = "none"

                crypttab_path = "/mnt/etc/crypttab"
                existing_crypttab = ""
                if os.path.exists(crypttab_path):
                    with open(crypttab_path, "r", encoding="utf-8") as cf:
                        existing_crypttab = cf.read()

                if not re.search(rf"^{re.escape(luks_name)}\s", existing_crypttab, re.MULTILINE):
                    target_spec = f"UUID={dev_uuid}" if dev_uuid else device
                    with open(crypttab_path, "a", encoding="utf-8") as cf:
                        cf.write(f"{luks_name}  {target_spec}  {crypttab_key}  luks,discard\n")
                    logger.info(f"Added {luks_name} to /etc/crypttab")

                dev_spec = f"/dev/mapper/{luks_name}"
            elif dev_uuid:
                dev_spec = f"UUID={dev_uuid}"
            else:
                logger.warning(f"Could not resolve UUID for {device}, falling back to path")
                dev_spec = device
            
            key = type_map.get(disk_type, "mount_ops_ssd")
            type_opts = disk_cfg.get(key, "")
            other_opts = disk_cfg.get("mount_ops_oth", "")
            opts = ",".join(o for o in [type_opts, other_opts] if o) or "defaults"

            # Create mount point in /mnt
            os.makedirs(f"/mnt{mountpoint}", exist_ok=True)
            entries.append(f"{dev_spec}  {mountpoint}  btrfs  {opts}  0 2")

    # Bind Mounts
    binds = config.get("bind_mounts", [])
    if binds:
        entries.append("")
        entries.append("# Bind Mounts")
        for b in binds:
            src = b["source"]
            tgt = b["target"]
            os.makedirs(f"/mnt{tgt}", exist_ok=True)
            entries.append(f"{src}  {tgt}  none  bind  0 0")

    if entries:
        with open(fstab_path, "a", encoding="utf-8") as f:
            for entry in entries:
                f.write(f"{entry}\n")

# ------------------------
# Config System
# ------------------------

def set_hostname(config):
    hostname = config["system"]["hostname"]
    if not re.match(r'^[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?$', hostname):
        raise ValueError(f"Invalid hostname: {hostname!r}")
    with open("/mnt/etc/hostname", "w", encoding="utf-8") as f:
        f.write(f"{hostname}\n")

def set_timezone(config):
    tz = config["system"]["timezone"]
    if not re.match(r'^[A-Za-z0-9_/+-]+$', tz) or not os.path.exists(f"/usr/share/zoneinfo/{tz}"):
        raise ValueError(f"Invalid or unknown timezone: {tz!r}")
    chroot(f"ln -sf /usr/share/zoneinfo/{tz} /etc/localtime")
    chroot("hwclock --systohc")
    chroot("systemctl enable systemd-timesyncd")

def configure_locales():
    chroot("sed -i 's/#\\(en_US.UTF-8\\)/\\1/' /etc/locale.gen")
    chroot("locale-gen")
    with open("/mnt/etc/locale.conf", "w", encoding="utf-8") as f:
        f.write("LANG=en_US.UTF-8\n")
    with open("/mnt/etc/vconsole.conf", "w", encoding="utf-8") as f:
        f.write("KEYMAP=us\n")

def create_user(config):
    user = config["system"]["username"]
    fullname = config["system"].get("fullname", user)
    quoted_user = shlex.quote(user)
    quoted_fullname = shlex.quote(fullname)
    chroot(f"id -u {quoted_user} >/dev/null 2>&1 || useradd -m -s /bin/zsh -c {quoted_fullname} {quoted_user}")
    chroot("groupadd -rf adbusers")
    chroot(f"usermod -aG wheel,uucp,adbusers {quoted_user}")
    os.makedirs("/mnt/etc/sudoers.d", exist_ok=True)
    with open("/mnt/etc/sudoers.d/10-wheel", "w", encoding="utf-8") as f:
        f.write("%wheel ALL=(ALL:ALL) ALL\n")
    run("chmod 440 /mnt/etc/sudoers.d/10-wheel")

def set_passwords(config):
    root_pw = config["system"].get("root_password")
    user = config["system"]["username"]
    user_pw = config["system"].get("user_password")

    payload = []
    if root_pw:
        payload.append(f"root:{root_pw}")
    if user_pw:
        payload.append(f"{user}:{user_pw}")

    if payload:
        logger.info("Setting system passwords securely via stdin")
        input_data = "\n".join(payload) + "\n"
        run("arch-chroot /mnt chpasswd", check=True, log_cmd=False, input_data=input_data)

def configure_autologin(config):
    from core.desktop import _is_gnome, is_standalone_hyprland
    user = config["system"]["username"]

    if _is_gnome(config):
        if not config["system"].get("autologin"):
            return
        logger.info(f"Enabling GDM autologin for {user}")
        conf_path = "/etc/gdm/custom.conf"
        # The script ensures [daemon] section exists and adds autologin lines.
        # It handles cases where the file might not exist yet by creating it.
        script = f"""
mkdir -p /etc/gdm
if [ ! -f {conf_path} ]; then
  echo -e "[daemon]\\nAutomaticLoginEnable=True\\nAutomaticLogin={user}" > {conf_path}
else
  sed -i '/^AutomaticLoginEnable/d' {conf_path}
  sed -i '/^AutomaticLogin/d' {conf_path}
  if grep -q "\\[daemon\\]" {conf_path}; then
    sed -i '/\\[daemon\\]/a AutomaticLoginEnable=True\\nAutomaticLogin={user}' {conf_path}
  else
    echo -e "\\n[daemon]\\nAutomaticLoginEnable=True\\nAutomaticLogin={user}" >> {conf_path}
  fi
fi
"""
        chroot(script)
    elif is_standalone_hyprland(config):
        logger.info(f"Configuring TTY1 autologin and Hyprland autostart for {user} (no display manager)")
        dropin_dir = "/mnt/etc/systemd/system/getty@tty1.service.d"
        os.makedirs(dropin_dir, exist_ok=True)
        autologin_path = os.path.join(dropin_dir, "autologin.conf")
        with open(autologin_path, "w", encoding="utf-8") as f:
            f.write(f"""[Service]
ExecStart=
ExecStart=-/sbin/agetty -o '-p -f -- \\\\u' --noclear --autologin {user} %I $TERM
""")

        profile_dir = "/mnt/etc/profile.d"
        os.makedirs(profile_dir, exist_ok=True)
        autostart_path = os.path.join(profile_dir, "hyprland-autostart.sh")
        with open(autostart_path, "w", encoding="utf-8") as f:
            f.write(f"""# Automatically launch Hyprland on TTY1 login for standalone Hyprland
if [ -z "$DISPLAY" ] && [ -z "$WAYLAND_DISPLAY" ] && [ "$XDG_VTNR" -eq 1 ] && [ "$(id -un)" = "{user}" ]; then
    if command -v start-hyprland >/dev/null 2>&1; then
        exec start-hyprland
    else
        exec Hyprland
    fi
fi
""")
        run(f"chmod 755 {autostart_path}", check=False)

def configure_resolved():
    logger.info("Configuring systemd-resolved and NetworkManager integration")
    run("mkdir -p /mnt/etc/NetworkManager/conf.d")
    run("printf '[main]\\ndns=systemd-resolved\\n' > /mnt/etc/NetworkManager/conf.d/dns.conf")
    run("rm -f /mnt/etc/resolv.conf && ln -sf /run/systemd/resolve/stub-resolv.conf /mnt/etc/resolv.conf")

def configure_wifi_connections(config):
    wifi_data = config.get("network", {}).get("wifi", {})
    if not wifi_data:
        return

    networks = []
    if isinstance(wifi_data, list):
        networks = wifi_data
    elif isinstance(wifi_data, dict):
        if "networks" in wifi_data and isinstance(wifi_data["networks"], list):
            networks = wifi_data["networks"]
        elif wifi_data.get("ssid"):
            networks = [wifi_data]

    if not networks:
        return

    conns_dir = "/mnt/etc/NetworkManager/system-connections"
    run(f"mkdir -p '{conns_dir}'")
    run(f"chmod 700 '{conns_dir}'")

    import uuid
    for net in networks:
        ssid = net.get("ssid")
        if not ssid:
            continue
        ssid = str(ssid).strip()
        if not ssid:
            continue
        password = net.get("password")
        logger.info(f"Persisting NetworkManager WiFi connection for '{ssid}'")

        conn_uuid = str(uuid.uuid4())
        safe_name = re.sub(r"[^\w\-.]", "_", ssid)
        keyfile_path = f"{conns_dir}/{safe_name}.nmconnection"

        lines = [
            "[connection]",
            f"id={ssid}",
            f"uuid={conn_uuid}",
            "type=wifi",
            "autoconnect=true",
            "",
            "[wifi]",
            "mode=infrastructure",
            f"ssid={ssid}",
            "",
        ]

        if password is not None and str(password) != "":
            lines.extend([
                "[wifi-security]",
                "auth-alg=open",
                "key-mgmt=wpa-psk",
                f"psk={password}",
                "",
            ])

        lines.extend([
            "[ipv4]",
            "method=auto",
            "",
            "[ipv6]",
            "method=auto",
            "",
        ])

        content = "\n".join(lines)
        with open(keyfile_path, "w") as f:
            f.write(content)
        run(f"chmod 600 '{keyfile_path}'")
        logger.info(f"NetworkManager WiFi connection saved to {keyfile_path}")

def initial_config(config):
    logger.info("Configuring system (chroot)")
    set_hostname(config)
    set_timezone(config)
    configure_locales()
    create_user(config)
    set_passwords(config)
    configure_autologin(config)
    configure_resolved()
    configure_wifi_connections(config)

# ------------------------
# Tweaks
# ------------------------

def makepkg_block():
    return r"""
# makepkg (parallel builds)
if grep -q "^#MAKEFLAGS=" /etc/makepkg.conf; then
  sed -i "s/^#MAKEFLAGS=.*/MAKEFLAGS=\"-j\$(nproc)\"/" /etc/makepkg.conf
elif grep -q "^MAKEFLAGS=" /etc/makepkg.conf; then
  sed -i "s/^MAKEFLAGS=.*/MAKEFLAGS=\"-j\$(nproc)\"/" /etc/makepkg.conf
else
  echo "MAKEFLAGS=\"-j\$(nproc)\"" >> /etc/makepkg.conf
fi

# makepkg (persistent AUR package cache destination in @pkg /var/cache/pacman/pkg)
if grep -q "^#PKGDEST=" /etc/makepkg.conf; then
  sed -i 's|^#PKGDEST=.*|PKGDEST="/var/cache/pacman/pkg"|' /etc/makepkg.conf
elif grep -q "^PKGDEST=" /etc/makepkg.conf; then
  sed -i 's|^PKGDEST=.*|PKGDEST="/var/cache/pacman/pkg"|' /etc/makepkg.conf
else
  echo 'PKGDEST="/var/cache/pacman/pkg"' >> /etc/makepkg.conf
fi

# Ensure wheel group has write access to package cache for user AUR builds
mkdir -p /var/cache/pacman/pkg
chown root:wheel /var/cache/pacman/pkg
chmod 775 /var/cache/pacman/pkg
chmod g+s /var/cache/pacman/pkg
if command -v setfacl >/dev/null 2>&1; then
  setfacl -d -m g:wheel:rwX /var/cache/pacman/pkg 2>/dev/null || true
fi
"""


def pacman_block():
    return r"""
# pacman color
sed -i "s/^#Color/Color/" /etc/pacman.conf
"""

def sysctl_block():
    return r"""
# Network performance improvements
mkdir -p /etc/sysctl.d
printf '%s\n' \
  'net.core.default_qdisc=fq' \
  'net.ipv4.tcp_congestion_control=bbr' \
  'net.core.rmem_max=16777216' \
  'net.core.wmem_max=16777216' \
  'net.ipv4.tcp_rmem=4096 87380 16777216' \
  'net.ipv4.tcp_wmem=4096 65536 16777216' \
  'net.core.somaxconn=65535' \
  'net.core.netdev_max_backlog=65535' \
  'net.ipv4.tcp_slow_start_after_idle=0' \
  'net.ipv4.tcp_mtu_probing=1' \
  'net.ipv4.tcp_fastopen=3' \
  > /etc/sysctl.d/10_network_improvements.conf
"""


def journald_block():
    return r"""
# Cap systemd-journald size to prevent excessive log growth
mkdir -p /etc/systemd/journald.conf.d
cat << 'EOF' > /etc/systemd/journald.conf.d/00-journal-size.conf
[Journal]
SystemMaxUse=100M
SystemMaxFileSize=20M
EOF
"""


def initial_tweaks(config):
    script = "\n".join([
        "set -e",
        makepkg_block(),
        pacman_block(),
        sysctl_block(),
        journald_block(),
    ])
    chroot(script)
