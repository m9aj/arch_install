# Hyprland & Quickshell Assets (Renovatio)

Hyprland and Quickshell configurations live in [`m9aj/Renovatio`](https://github.com/m9aj/Renovatio.git).

During post-reboot setup, [`postreboot/hyprland.py`](../../postreboot/hyprland.py) reuses `~/Projects/renovatio` if already present (or clones it otherwise), runs `./setup install --skip-system --aur-helper paru --noconfirm`, restores `settings.json` to `~/.local/state/quickshell/settings.json`, and generates `~/.config/hypr/custom-keybindings.lua`.

- **`settings.json`**: Persisted Quickshell UI and compositor settings (island layout, bar icons, blur, dock, display scale).
