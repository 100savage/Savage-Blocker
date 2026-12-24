# Changelog

## 2.1

- Persist window geometry and dark/light theme in `/var/lib/savage-blocker/settings.json`;
  default to a larger screen-aware size and import geometry saved by patched 2.0.
- Apply added domains immediately to `/etc/hosts`; validate and deduplicate domains.
- Remove only matching blocklist lines when unblocking, preserving other hosts entries.
- Atomic writes for `/etc/hosts`, merged hosts and settings, with automatic backup.
- Fail safely when blocklist downloads fail; report partial failures in the GUI.
- Use a private temporary directory and an exclusive lock to avoid concurrent clobbering.
- Move runtime state from `/usr/share/blocker` to `/var/lib/savage-blocker`, with
  automatic migration of custom domains on upgrade.
- Fix `DEBIAN/preinst` (directory check, no `sudo`, preserve user data) and add
  `prerm`/`postrm` and `DEBIAN/copyright`.
- Fix desktop launcher authentication (`Terminal=false`) and metadata.
- Disable controls during background work; guard callbacks against destroyed widgets.
- Portable Tk fonts, centered dialogs, Escape-to-close, clean CLI error messages.
- Self-elevating launcher (`pkexec` with `sudo` fallback); preserve non-Savage
  `/etc/hosts` entries; threaded `add_domain`; 0600 log permissions; stable cron
  script; fix busy-state race and multi-domain line removal.
- Streaming append/check for large `/etc/hosts`, logrotate config, atomic cron
  writes, geometry clamping, directory fsync, and improved legacy-data migration.
- Fix launcher X11 authentication under `pkexec` (prefer non-interactive `sudo`;
  pass `XAUTHORITY` when using `pkexec`) and log uncaught GUI errors.
- Left-align the main menu, title, description and control buttons, with a
  short explanatory description under each main menu action (stays on one line
  when space allows and wraps on narrow windows).
- Restyle the category selection dialog to match the main window: left-aligned
  heading/intro, per-category descriptions, card-based layout, and adaptive
  text wrapping.
- Add a note in the main window that no blocklist catches every ad and point
  users to "Add a Website to Block"; center the title with auto-resize and
  left-justify the intro text using the same adaptive wrapping as the menu item
  descriptions (one line when space allows, clean wrap when narrow).
- Task completion results (including partial-update summaries) are written to
  the in-app log and status line instead of showing success pop-ups; input,
  confirmation, and error dialogs still appear.

## 2.0

- Python 3 Tkinter GUI, curated blocklists, custom domain blocking, monthly auto-update.
