# Savage Blocker 2.1

A privacy and security tool for Debian-based Linux systems that blocks ads,
malware, ransomware, tracking, pornography, gambling, social media, and Bitcoin
miners by managing `/etc/hosts`.

## Requirements

- Python 3.6+, `python3-tk`
- Root privileges to modify `/etc/hosts` (the launcher uses non-interactive
  `sudo` when available, otherwise `pkexec` for graphical authentication; both
  preserve/restore X11 access for the GUI)

## Usage

Launch **Savage Blocker** from your application menu (or run
`/usr/bin/blocker.sh`, which prompts for privileges itself). Command-line options:

```
sudo /usr/bin/blocker_gui.py --update [categories...]
sudo /usr/bin/blocker_gui.py --add example.com
sudo /usr/bin/blocker_gui.py --remove example.com
sudo /usr/bin/blocker_gui.py --reset
```

Categories: `ads`, `ransomware`, `tracking`, `porn`, `gambling`, `social`, `bitcoin`.

## What's new in 2.1

- **Opens at a comfortable, screen-aware size** (about 1400×1000 on large displays),
  remembers your window size/position and theme across launches, and imports the
  size saved by the patched 2.0 install.
- **Add/remove takes effect immediately** without re-downloading all blocklists;
  domain names are validated before use and additions run in a background thread.
- **Atomic `/etc/hosts` writes** with an automatic backup at
  `/var/lib/savage-blocker/hosts.backup`; non-Savage custom entries in
  `/etc/hosts` are preserved during updates and reset.
- **Safe downloads**: failures are reported, and an all-failed update never
  wipes your existing protection. Unnecessary 1-second delays removed.
- **Concurrent-run lock** so the GUI and monthly cron job cannot clash.
- **State moved to `/var/lib/savage-blocker/`**; custom domains from 2.0 are
  migrated automatically on upgrade.
- **Self-elevating launcher** that uses non-interactive `sudo` when available and
  `pkexec` (with X11 authorization preserved) otherwise, plus clean
  `prerm`/`postrm` maintenance scripts.
- Task completion messages appear in the in-app log and status bar (no success
  pop-ups); dialogs still appear for input, confirmation, and errors.
- Centered, auto-adjusting title; left-aligned main menu and category dialog with
  descriptions under each item; main window note explaining that no blocklist
  catches every ad and pointing to "Add a Website to Block"; intro text using the
  same adaptive wrapping as the menu descriptions; portable Tk fonts and
  screen-capped centered dialogs.

## Restoring /etc/hosts

The previous hosts file is saved to `/var/lib/savage-blocker/hosts.backup`
before any change. You can also disable all blocking with:

```
sudo /usr/bin/blocker_gui.py --reset
```

Uninstalling the package does **not** reset `/etc/hosts`; run `--reset` first
if you want blocking removed. `apt purge savage-blocker` removes the state
directory and monthly cron job.

## Building the .deb

Build from the extracted package folder with root-owned files (important: the
scripts run as root, so they must not be owned by a regular user):

```
sudo dpkg-deb --build --root-owner-group savage_blocker_2.1_all
```

## License

GNU GPL v3 or later. See `/usr/share/doc/savage-blocker/copyright`.
