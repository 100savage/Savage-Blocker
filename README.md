# The Savage Blocker

![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)
![Version: 2.1](https://img.shields.io/badge/Version-2.1-green.svg)
![Platform: Debian/Ubuntu](https://img.shields.io/badge/Platform-Debian%2FUbuntu-orange.svg)

The Savage Blocker is a powerful tool for Debian-based Linux systems (e.g., Debian/Ubuntu/Linux Mint) that blocks unwanted websites, including ads, malware, ransomware, tracking, pornography, gambling, social media, and Bitcoin miners. By updating `/etc/hosts` with curated blocklists, it enhances privacy, reduces distractions, saves bandwidth, and speeds up web browsing.

**Version 2.1** builds on the Python 3 GUI with persistent window size and theme, a larger screen-aware opening size, immediate add/unblock without re-downloading blocklists, safe atomic `/etc/hosts` writes that preserve your own custom entries, a self-elevating launcher, a restyled left-aligned interface with helpful descriptions, and state stored safely under `/var/lib/savage-blocker/`.

## Features

- **Block Websites by Category**:
  - Ads and Malware
  - Ransomware
  - Tracking
  - Pornography
  - Gambling
  - Social Media
  - Bitcoin Miners
  - Each category includes a plain-language description in the selection dialog.
- **Custom Domain Blocking**: Add or remove specific domains from the block list; changes apply immediately without re-downloading all blocklists. Domain names are validated before use.
- **Persistent Custom Extra Block List**: Domains added manually are stored in `/var/lib/savage-blocker/extra` (migrated automatically from `/usr/share/blocker/extra` on upgrade) and included in future updates.
- **Preserves Non-Savage `/etc/hosts` Entries**: Your own static mappings and comments are kept during updates and reset under a `# Preserved custom entries` block.
- **Reset Blocking**: Remove all downloaded blocklist rules and restore the default hosts file with one click; custom domains you added stay saved for the next update.
- **Remembers Window Size & Theme**: Window geometry and dark/light theme are saved in `/var/lib/savage-blocker/settings.json`. Fresh installs open at a comfortable, screen-aware size (about 1400×1000 on large displays), and geometry saved by patched 2.0 installs is imported on upgrade. Saved geometry is clamped to the current screen.
- **Dark/Light Theme**: Toggle between dark and light themes on the fly. All dialogs and popups match the selected theme.
- **Left-Aligned, Descriptive Interface**: The **"Savage Blocker"** title is centered and re-centers automatically on resize; main menu items and the category pop-up are left-justified with short descriptions under each item so end users know what each option does. The intro text uses the same adaptive wrapping as the menu descriptions — one line when space allows, clean wrap when narrow — and notes that no blocklist catches every ad, pointing to **Add a Website to Block** for anything that gets through.
- **Real-Time Progress**: Progress bar and status updates during downloads and processing. Task completion messages (including partial-update summaries) go to the built-in log and status line instead of pop-up dialogs; pop-ups are reserved for entering information, confirming actions, and errors.
- **Built-in Log Viewer**: Scrollable log output integrated into the main window.
- **Threaded Operations**: Downloads, processing, and domain additions run in background threads without freezing the UI; controls are disabled during busy work and the busy state is released before result dialogs appear.
- **Environment Checks**: Warnings for unsupported operating systems and missing root privileges.
- **Internet Connectivity Check**: Verifies network access before attempting downloads.
- **Safe Downloads**: Per-source failures (including HTTP errors) are counted and reported; an all-failed update leaves your existing `/etc/hosts` protection untouched.
- **Deduplication**: Automatically removes duplicate entries across overlapping blocklist sources.
- **Atomic `/etc/hosts` Writes**: Changes are written to a temporary file, fsynced, and renamed into place, with an automatic backup at `/var/lib/savage-blocker/hosts.backup`. Streaming append/check keeps large (1.5M+ line) hosts files fast and low-memory.
- **Concurrent-Run Lock**: An exclusive lock file (`/var/lib/savage-blocker/.lock`) prevents the GUI and monthly cron job from clobbering each other.
- **Monthly Auto-Update**: Enable scheduled updates via `cron.monthly` — choose exactly which categories to include. The cron script uses stable installed paths.
- **Self-Elevating Launcher**: `/usr/bin/blocker.sh` uses non-interactive `sudo` when available, otherwise `pkexec` with X11 authorization preserved, so launching from the application menu just works.
- **Logging & Rotation**: Detailed logs in `/var/log/savage-blocker.log` (0600 root:root), rotated monthly by logrotate.
- **CLI Mode**: Full command-line interface for headless or scripted use.
- **Clean Package Lifecycle**: `preinst` migrates legacy data, `prerm` stops cron, and `postrm` cleans up state/logs on purge.
- **Easy Installation**: Available as a `.deb` package.

## Screenshot Main Menu Dark Mode


![Menu 1](https://raw.githubusercontent.com/100savage/Savage-Blocker/main/images/menu1.png)

## Screenshot Main Menu Light mode

![Menu 2](https://raw.githubusercontent.com/100savage/Savage-Blocker/main/images/menu2.png)

## Installation

### Option 1: Install via .deb Package (Recommended)

1. **Download the Package**:
   - Get `savage_blocker_2.1_all.deb` from the [repository](https://github.com/100savage/Savage-Blocker/blob/main/savage_blocker_2.1_all.deb).
2. **Install**:
   ```bash
   sudo dpkg -i savage_blocker_2.1_all.deb
   sudo apt-get install -f  # Resolve dependencies if needed
   ```
   Dependencies: `python3`, `python3-tk`, and `pkexec | sudo`.
   The Savage Blocker app will appear in your application menu.

### Option 2: Manual Installation

1. **Clone the Repository**:
   ```bash
   git clone https://github.com/100savage/Savage-Blocker.git
   cd Savage-Blocker/savage_blocker_2.1_all
   ```
2. **Install Dependencies**:
   ```bash
   sudo apt-get update
   sudo apt-get install python3 python3-tk
   ```
3. **Run the Launcher or Python Script Directly**:
   ```bash
   /usr/bin/blocker.sh
   # or
   sudo python3 -I usr/bin/blocker_gui.py
   ```

### Building the .deb

Build from the extracted package folder with root-owned files (important: the scripts run as root, so they must not be owned by a regular user):

```bash
cd Savage-Blocker
sudo dpkg-deb --build --root-owner-group savage_blocker_2.1_all
sudo chown "$USER:$USER" savage_blocker_2.1_all.deb
```

## Usage

### GUI Mode (Default)

Launch **Savage Blocker** from your application menu, or run:

```bash
/usr/bin/blocker.sh
```

The launcher prompts for root privileges itself (`sudo` or `pkexec`). You can also start the GUI directly with `sudo python3 -I /usr/bin/blocker_gui.py --gui`.

The main window shows four left-aligned action buttons, each with a description underneath:
- **Update Block Lists** — Download the latest blocklists and apply them to `/etc/hosts`. Choose which categories to block.
- **Add a Website to Block** — Block a single domain right away by adding it to your custom block list.
- **Unblock a Website** — Remove a domain from your custom list and from the active hosts file.
- **Disable All Blocking** — Remove all downloaded blocklist rules and restore the default hosts file. Custom domains you added stay saved for the next update.

Bottom bar controls:
- **Switch to Light/Dark mode** — Toggle the theme.
- **Enable/Disable Monthly Auto-Update** — Activate scheduled updates. A left-aligned category dialog with descriptions lets you pick which categories to include.
- **Exit** — Close the application.

### CLI Mode
```bash
sudo python3 /usr/bin/blocker_gui.py --update              # Update all categories
sudo python3 /usr/bin/blocker_gui.py --update ads porn      # Update specific categories
sudo python3 /usr/bin/blocker_gui.py --add example.com      # Block a domain
sudo python3 /usr/bin/blocker_gui.py --remove example.com   # Unblock a domain
sudo python3 /usr/bin/blocker_gui.py --reset                # Disable all blocking
sudo python3 /usr/bin/blocker_gui.py --setup                # Create data directory and files
sudo python3 /usr/bin/blocker_gui.py --gui                  # Launch GUI from CLI
```

Available categories for `--update`:
`ads`, `ransomware`, `tracking`, `porn`, `gambling`, `social`, `bitcoin`

**Tip**: Run monthly to keep blocklists updated. Enable **Monthly Auto-Update** in the GUI to automate this.

## Auto-Update Details

When you enable **Monthly Auto-Update** from the GUI:
1. A left-aligned category selection dialog appears with a description for each category — choose exactly which categories to include.
2. Your selections are saved to `/var/lib/savage-blocker/auto-update-categories`.
3. A cron script is installed at `/etc/cron.monthly/savage-blocker` using stable installed paths and your validated selections.
4. Cron runs the script automatically once per month with your chosen categories.

To change categories later, disable auto-update and re-enable it — the category dialog will appear again.

Disabling auto-update removes both the cron script and the category selection file.

## State Files & Restoring /etc/hosts

Version 2.1 stores all runtime state in `/var/lib/savage-blocker/`:

| File | Purpose |
| --- | --- |
| `extra` | Custom domains added by you |
| `hosts` | Cached merged hosts file |
| `hosts.backup` | Automatic backup of the previous `/etc/hosts` |
| `settings.json` | Saved window geometry and theme |
| `.lock` | Exclusive lock preventing concurrent runs |
| `auto-update-categories` | Categories selected for monthly auto-update |

Custom domains and settings from 2.0 are migrated automatically on upgrade.

To restore your previous hosts file, copy `/var/lib/savage-blocker/hosts.backup` back to `/etc/hosts`, or disable all blocking with:

```bash
sudo python3 /usr/bin/blocker_gui.py --reset
```

Uninstalling the package does **not** reset `/etc/hosts`; run `--reset` first if you want blocking removed. `apt purge savage-blocker` removes the state directory, monthly cron job, and log file.

## Blocklist Sources

- [StevenBlack Hosts](https://github.com/StevenBlack/hosts)
- [Blocklist Project](https://blocklistproject.github.io/Lists)
- [NoCoin Adblock List](https://github.com/hoshsadiq/adblock-nocoin-list)
- [Anti-WebMiner](https://github.com/greatis/Anti-WebMiner)

## Logging and Troubleshooting

- **GUI Log Viewer**: Scrollable log output is shown in the main window.
- **Debug Log**: All operations are logged to `/var/log/savage-blocker.log` (mode 0600, root:root) and rotated monthly via `/etc/logrotate.d/savage-blocker`.
- **CLI Troubleshooting**:
  ```bash
  sudo python3 -I /usr/bin/blocker_gui.py --update 2>&1 | tee /tmp/savage-blocker-output.log
  ```

## Changelog

### Version 2.1 (December 2026)
- **Window Size & Theme Persistence**: Geometry and dark/light theme saved to `/var/lib/savage-blocker/settings.json`; larger screen-aware first-launch size (about 1400×1000), legacy 2.0 geometry import, and screen-bound clamping.
- **Immediate Add/Remove**: Added domains apply to `/etc/hosts` right away without re-downloading blocklists, validated and deduplicated, with streaming append/check for large hosts files. Unblocking removes only the target domain token from matching lines.
- **Atomic & Non-Destructive Hosts Writes**: Atomic temp-file writes with directory fsync and automatic backup; non-Savage custom entries and comments preserved across updates and reset.
- **Resilient Downloads**: All download error types (including `http.client.HTTPException`) handled per source; partial failures reported, and an all-failed update never clears existing protection. Removed unnecessary 1-second delays.
- **Private State & Concurrency Safety**: Runtime state moved from `/usr/share/blocker` to `/var/lib/savage-blocker` with automatic migration of legacy custom domains; exclusive lock prevents GUI/cron clashes.
- **Launcher & X11 Fix**: Self-elevating `/usr/bin/blocker.sh` prefers non-interactive `sudo` and falls back to `pkexec` with `XAUTHORITY` forwarded so the GUI always opens from the menu; `python3 -I` hardens against environment injection; `.desktop` metadata cleaned up.
- **UI Polish**: Centered, auto-adjusting "Savage Blocker" title; left-aligned main menu, intro, and control buttons with one-line explanatory descriptions under each main action; left-aligned category selection dialog with per-category descriptions; intro text sharing the same adaptive wrapping as the menu descriptions and noting that no blocklist catches every ad, pointing to **Add a Website to Block**; completion messages shown in the log/status bar instead of success pop-ups; portable Tk fonts, screen-capped centered dialogs, Escape-to-close, fixed busy-state race, and uncaught GUI errors logged.
- **Auto-Update & Packaging**: Stable cron paths with validated/shell-quoted categories, atomic cron writes, cleanup of categories file when disabled, `logrotate` config, 0600 log permissions, fixed `DEBIAN/preinst` migration, added `prerm`/`postrm`/`copyright`/`md5sums`, and root-owned package builds.

### Version 2.0 (June 2026)
- **New Python 3 GUI**: Complete rewrite with native tkinter interface.
- **Dark/Light Theme**: Toggle between dark and light themes on the fly. All dialogs and popups match the selected theme.
- **Monthly Auto-Update**: Enable scheduled cron.monthly updates with per-category selection.
- **Custom Extra Block List**: Persisted custom domains at `/usr/share/blocker/extra`.
- **Threaded Operations**: Downloads and processing run in background threads.
- **Real-Time Progress**: Progress bar and status updates during all operations.
- **Built-in Log Viewer**: Scrollable log output integrated into the main window.
- **Internet Connectivity Check**: Verifies network before downloading.
- **Environment Checks**: Warnings for unsupported OS and missing root privileges.
- **Deduplication**: Removes duplicate domains across overlapping blocklist sources.
- **Improved Error Handling**: Comprehensive error handling with user-friendly dialog messages.
- **CLI Support**: Full command-line interface with `--update`, `--add`, `--remove`, `--reset`, `--setup`, and `--gui` flags.
- **Header File Management**: Formatted header with timestamp in `/etc/hosts`.
- **Debug Logging**: Detailed logging to `/tmp/savage-blocker.log`.
- **New .deb Package**: Simplified installation with automatic dependency resolution.

### Version 1.3 (April 2026)
- **New .deb Package**: Simplifies installation with dependencies and file setup.
- **Improved Timestamp**: Enhanced date format in `/etc/hosts` for better tracking of updates.
- **Improved Code**: Enhanced speed and stability.

### Version 1.2 (October 2025)
- **Improved Zenity Detection**: Explicit `/usr/bin/zenity` check for reliability.
- **Better Display Handling**: Validates `$DISPLAY=:0` for consistent GUI performance.
- **Enhanced Logging**: Detailed logs and clear error messages to `/tmp/savage-blocker.log`.
- **Remove duplicate entries**: Eliminates redundant domains from overlapping blocklist sources.
- **Sort entries**: Sorts blocked domains alphabetically in `/etc/hosts`.
- **Add timestamp to hosts file**: Includes the date of the last run as a comment.
- **Updated license to GNU GPL v3.0**.

## Contributing

Contributions are welcome! To contribute:
1. Fork the repository.
2. Create a branch (`git checkout -b feature-name`).
3. Commit changes (`git commit -m "Add feature"`).
4. Push to the branch (`git push origin feature-name`).
5. Open a pull request.

Report issues via [Issues](https://github.com/100savage/Savage-Blocker/issues). See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Licensed under the [GNU General Public License v3.0](LICENSE).

© 2025-2026 100savage
