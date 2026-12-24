#!/usr/bin/env python3
"""
Savage Blocker 2.1 - Python Edition
A tool for Debian-based Linux systems to block ads, malware, tracking,
pornography, gambling, social media, and Bitcoin miners via /etc/hosts.

Original bash version: https://github.com/100savage/Savage-Blocker
Licensed under GNU GPL v3.0
"""

import os
import re
import sys
import stat
import shlex
import shutil
import socket
import json
import logging
import platform
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen, Request

try:
    import fcntl
except ImportError:  # pragma: no cover - non-Linux fallback
    fcntl = None

try:
    from tkinter import (
        Tk, Toplevel, Frame, Label, Button, Checkbutton,
        Entry, Text, Scrollbar, BooleanVar, TclError,
    )
    from tkinter.ttk import Progressbar, Style
except ImportError:
    Tk = Toplevel = Frame = Label = Button = Checkbutton = Entry = Text = Scrollbar = BooleanVar = TclError = Progressbar = Style = None


def _reload_tkinter():
    global Tk, Toplevel, Frame, Label, Button, Checkbutton, Entry, Text, Scrollbar, BooleanVar, TclError, Progressbar, Style
    if Tk is not None:
        return
    from tkinter import (
        Tk as _Tk, Toplevel as _Toplevel, Frame as _Frame,
        Label as _Label, Button as _Button, Checkbutton as _Checkbutton,
        Entry as _Entry, Text as _Text, Scrollbar as _Scrollbar,
        BooleanVar as _BooleanVar, TclError as _TclError,
    )
    from tkinter.ttk import Progressbar as _Progressbar, Style as _Style
    Tk, Toplevel, Frame, Label, Button, Checkbutton, Entry, Text, Scrollbar, BooleanVar, TclError, Progressbar, Style = (
        _Tk, _Toplevel, _Frame, _Label, _Button, _Checkbutton,
        _Entry, _Text, _Scrollbar, _BooleanVar, _TclError,
        _Progressbar, _Style,
    )


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
BLOCKER_DIR = Path("/usr/share/blocker")
STATE_DIR = Path("/var/lib/savage-blocker")
HOSTS_PATH = Path("/etc/hosts")
HEADER_FILE = BLOCKER_DIR / "header"
BLANK_FILE = BLOCKER_DIR / "blank"
EXTRA_FILE = STATE_DIR / "extra"
MERGED_FILE = STATE_DIR / "hosts"
HOSTS_BACKUP = STATE_DIR / "hosts.backup"
SETTINGS_FILE = STATE_DIR / "settings.json"
LEGACY_GEOMETRY_FILE = STATE_DIR / "window-geometry"
LOCK_FILE = STATE_DIR / ".lock"
AUTO_UPDATE_PATH = Path("/etc/cron.monthly/savage-blocker")
AUTO_UPDATE_CATS_FILE = STATE_DIR / "auto-update-categories"
LEGACY_EXTRA_FILE = BLOCKER_DIR / "extra"

TIMEOUT = 30
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) Savage-Blocker-Python/2.1"
GEOMETRY_RE = re.compile(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$")
DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)"
    r"(?:\.(?!-)[a-z0-9-]{1,63}(?<!-))+$"
)
RESERVED_DOMAINS = frozenset((
    "localhost", "localhost.localdomain", "local",
    "0.0.0.0", "255.255.255.255", "broadcasthost",
))
HOST_LINE_RE = re.compile(r"^\s*(?:0\.0\.0\.0|127\.0\.0\.1)\s+(\S+)")

SHORT_CAT_MAP = {
    "Ads and Malware": "ads",
    "Ransomware": "ransomware",
    "Tracking": "tracking",
    "Pornography": "porn",
    "Gambling": "gambling",
    "Social Media": "social",
    "Bitcoin Miners": "bitcoin",
}

LONG_CAT_MAP = {v: k for k, v in SHORT_CAT_MAP.items()}

CATEGORY_DESCRIPTIONS = {
    "Ads and Malware": "Blocks advertising servers, malicious sites, and known malware domains.",
    "Ransomware": "Blocks ransomware command-and-control servers and software piracy sites.",
    "Tracking": "Blocks analytics, telemetry, and cross-site user tracking domains.",
    "Pornography": "Blocks adult content websites.",
    "Gambling": "Blocks online gambling and betting websites.",
    "Social Media": "Blocks social networking websites and related trackers.",
    "Bitcoin Miners": "Blocks cryptocurrency mining scripts and miner pools.",
}

BLOCKLIST_SOURCES = {
    "Ads and Malware": [
        "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts",
    ],
    "Ransomware": [
        "https://blocklistproject.github.io/Lists/ransomware.txt",
        "https://blocklistproject.github.io/Lists/piracy.txt",
    ],
    "Tracking": [
        "https://blocklistproject.github.io/Lists/tracking.txt",
    ],
    "Pornography": [
        "https://blocklistproject.github.io/Lists/porn.txt",
    ],
    "Gambling": [
        "https://blocklistproject.github.io/Lists/gambling.txt",
    ],
    "Social Media": [
        "https://raw.githubusercontent.com/StevenBlack/hosts/master/alternates/social-only/hosts",
    ],
    "Bitcoin Miners": [
        "https://raw.githubusercontent.com/hoshsadiq/adblock-nocoin-list/master/hosts.txt",
        "https://raw.githubusercontent.com/greatis/Anti-WebMiner/master/hosts",
    ],
}

# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------
def is_linux():
    return platform.system() == "Linux"


def check_root():
    return os.geteuid() == 0


def validate_domain(domain):
    """Normalise and validate a user-supplied domain name.

    Returns the lowercase domain or raises ValueError with a friendly message.
    """
    domain = (domain or "").strip().lower()
    if not domain:
        raise ValueError("No domain entered.")
    if any(c in domain for c in ("\n", "\r", "\t", " ", "/", ":")):
        raise ValueError(f"Invalid domain '{domain}'. Enter a domain name only, e.g. example.com")
    if domain.startswith(".") or domain.endswith("."):
        domain = domain.strip(".")
    if domain in RESERVED_DOMAINS or re.fullmatch(r"[\d.]+", domain):
        raise ValueError(f"'{domain}' is not a valid domain to block.")
    if not DOMAIN_RE.match(domain):
        raise ValueError(f"Invalid domain '{domain}'. Enter a domain name only, e.g. example.com")
    return domain


def _fsync_dir(path):
    """Flush the directory entry after an atomic rename (best effort)."""
    try:
        fd = os.open(str(path), os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def _backup_once(path):
    if HOSTS_BACKUP.exists():
        return
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, HOSTS_BACKUP)


def _temp_file_for(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = 0o644
    if path.exists():
        try:
            mode = stat.S_IMODE(path.stat().st_mode)
        except OSError:
            pass
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    return fd, tmp_name, mode


def atomic_write_text(path, text, backup=False):
    """Write text to path atomically, preserving permissions and optionally backing up."""
    path = Path(path)
    if backup and path.exists():
        _backup_once(path)

    fd, tmp_name, mode = _temp_file_for(path)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
        _fsync_dir(path.parent)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def atomic_append_line(path, line, backup=False):
    """Append one line atomically via streaming copy (low memory for large hosts files)."""
    path = Path(path)
    if backup and path.exists():
        _backup_once(path)

    fd, tmp_name, mode = _temp_file_for(path)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as out:
            last_char = ""
            if path.exists():
                with path.open("r", encoding="utf-8", errors="replace") as src:
                    while True:
                        chunk = src.read(1024 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                        last_char = chunk[-1]
            if last_char and last_char != "\n":
                out.write("\n")
            out.write(line)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
        _fsync_dir(path.parent)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def extract_domains(text):
    domains = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = HOST_LINE_RE.match(line)
        if match:
            domain = match.group(1).lower().rstrip(".")
            if domain not in RESERVED_DOMAINS and DOMAIN_RE.match(domain):
                domains.add(domain)
    return sorted(domains)


# ---------------------------------------------------------------------------
# Logging (initialised only when an operation actually starts)
# ---------------------------------------------------------------------------
_log_initialized = False


def _init_logging():
    global _log_initialized
    if _log_initialized:
        return
    _log_initialized = True

    if check_root() and os.access("/var/log", os.W_OK):
        log_file = Path("/var/log/savage-blocker.log")
    else:
        log_file = Path.home() / ".cache" / "savage-blocker" / "savage-blocker.log"
        log_file.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(log_file.parent, 0o700)

    fd = os.open(str(log_file), os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
    try:
        os.chmod(log_file, 0o600)
    except OSError:
        pass
    handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
    os.close(fd)
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[handler],
    )
    _l = logging.getLogger("SavageBlocker")
    _l.info("Script started at %s", datetime.now().strftime("%a %b %d %H:%M:%S %Z %Y"))
    _l.info("Platform: %s %s", platform.system(), platform.release())
    _l.info("Python: %s", sys.version)
    if is_linux():
        _l.info("EUID: %s", os.geteuid())


log = logging.getLogger("SavageBlocker")


def internet_available():
    """Quick reachability check before downloading large blocklists."""
    try:
        socket.getaddrinfo("raw.githubusercontent.com", 443)
        return True
    except OSError as exc:
        log.warning("Internet check failed: %s", exc)
        return False


def download_url(url):
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read().decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Core blocking logic
# ---------------------------------------------------------------------------
class OperationLock:
    """Prevent concurrent GUI/cron runs from clobbering /etc/hosts."""

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else LOCK_FILE
        self._fd = None

    def __enter__(self):
        if fcntl is None:
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fd = os.open(str(self.path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(self._fd)
            self._fd = None
            raise RuntimeError(
                "Another Savage Blocker operation is already running. Please wait."
            )
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._fd is not None:
            try:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
            finally:
                os.close(self._fd)
                self._fd = None


class BlockerEngine:
    def __init__(self, status_callback=None, progress_callback=None):
        self.status_callback = status_callback
        self.progress_callback = progress_callback
        self._stop_flag = False

    def _status(self, msg):
        log.info(msg)
        if self.status_callback:
            self.status_callback(msg)

    def _progress(self, value, msg=""):
        if self.progress_callback:
            self.progress_callback(value, msg)

    def ensure_dirs(self):
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        BLOCKER_DIR.mkdir(parents=True, exist_ok=True)

        # Migrate custom domains from old versions that stored them in /usr/share
        if LEGACY_EXTRA_FILE.exists() and not EXTRA_FILE.exists():
            shutil.copy2(LEGACY_EXTRA_FILE, EXTRA_FILE)
            self._status("Migrated custom block list to /var/lib/savage-blocker")

        if not HEADER_FILE.exists():
            raise RuntimeError(f"Missing template file: {HEADER_FILE}")
        if not BLANK_FILE.exists():
            raise RuntimeError(f"Missing template file: {BLANK_FILE}")
        if not EXTRA_FILE.exists():
            EXTRA_FILE.touch()

    def _hosts_header(self, template):
        timestamp = f"# Updated on {datetime.now().strftime('%a %b %d %H:%M:%S %Z %Y')} #"
        return template.read_text(encoding="utf-8").replace("{{TIMESTAMP}}", timestamp)

    def _preserved_lines(self):
        """Return non-Savage entries in /etc/hosts so updates/reset don't erase them."""
        if not HOSTS_PATH.exists():
            return []
        template_lines = set()
        for tpl in (HEADER_FILE, BLANK_FILE):
            if tpl.exists():
                template_lines.update(
                    ln.strip()
                    for ln in tpl.read_text(encoding="utf-8", errors="replace").splitlines()
                    if ln.strip()
                )
        preserved = []
        with HOSTS_PATH.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                stripped = line.strip()
                if not stripped or stripped in template_lines:
                    continue
                if stripped.startswith("#"):
                    if (
                        "Savage Blocker" in stripped
                        or "Updated on" in stripped
                        or stripped == "# Preserved custom entries"
                        or set(stripped) <= set("# ")
                    ):
                        continue
                    preserved.append(line.rstrip("\r\n"))
                    continue
                parts = stripped.split()
                if parts[0] == "0.0.0.0" and len(parts) == 2:
                    continue  # managed blocklist entry
                preserved.append(line.rstrip("\r\n"))
        return preserved

    def _preserved_block(self):
        lines = self._preserved_lines()
        if not lines:
            return ""
        return "\n# Preserved custom entries\n" + "\n".join(lines) + "\n"

    def update_blocklists(self, categories):
        unknown = [c for c in categories if c not in BLOCKLIST_SOURCES]
        if unknown:
            raise ValueError(f"Unknown categories: {', '.join(unknown)}")

        urls = [(cat, url) for cat in categories for url in BLOCKLIST_SOURCES[cat]]
        if not urls:
            raise RuntimeError("No categories selected.")

        with OperationLock():
            if not internet_available():
                raise RuntimeError(
                    "No internet connection detected. "
                    "Please check your network and try again."
                )

            self._stop_flag = False
            self._status("Downloading blocklists...")
            all_domains = set()
            failed = []
            step = 0
            total = len(urls)

            with tempfile.TemporaryDirectory(prefix="savage-blocker-") as tmp:
                tmp_dir = Path(tmp)
                for cat, url in urls:
                    if self._stop_flag:
                        self._status("Update cancelled")
                        return {"domains": 0, "failed": [], "cancelled": True}
                    self._status(f"Downloading: {cat} ({url.split('/')[-1]})")
                    try:
                        data = download_url(url)
                        all_domains.update(extract_domains(data))
                    except Exception as exc:
                        log.warning("Failed to download %s: %s", url, exc)
                        failed.append(f"{cat}: {url.split('/')[-1]}")
                    step += 1
                    self._progress(int((step / total) * 85), f"Downloaded {step}/{total}")

            if not all_domains:
                raise RuntimeError(
                    "Could not download any blocklists. Your /etc/hosts was not changed.\n"
                    + ("Failed sources: " + ", ".join(failed) if failed else "")
                )

            if EXTRA_FILE.exists():
                all_domains.update(
                    extract_domains(EXTRA_FILE.read_text(encoding="utf-8", errors="replace"))
                )

            if self._stop_flag:
                self._status("Update cancelled")
                return {"domains": 0, "failed": [], "cancelled": True}

            self._progress(90, "Writing hosts file...")
            sorted_domains = sorted(all_domains)
            header_content = self._hosts_header(HEADER_FILE)
            merged = (
                header_content
                + "".join(f"0.0.0.0 {d}\n" for d in sorted_domains)
                + self._preserved_block()
            )

            atomic_write_text(HOSTS_PATH, merged, backup=True)
            try:
                atomic_write_text(MERGED_FILE, merged)
            except OSError as exc:
                log.warning("Could not update cached hosts file: %s", exc)

            self._progress(100, "Blocklists updated successfully!")
            summary = {"domains": len(sorted_domains), "failed": failed, "cancelled": False}
            if failed:
                self._status(
                    f"Applied {len(sorted_domains)} domains; {len(failed)} source(s) failed"
                )
            else:
                self._status(f"Blocklists applied to /etc/hosts ({len(sorted_domains)} domains)")
            return summary

    def reset_hosts(self):
        with OperationLock():
            content = self._hosts_header(BLANK_FILE) + self._preserved_block()
            atomic_write_text(HOSTS_PATH, content, backup=True)
            if MERGED_FILE.exists():
                MERGED_FILE.unlink()
            self._status("Hosts file reset to default (custom entries preserved)")

    def add_domain(self, domain):
        domain = validate_domain(domain)
        with OperationLock():
            entry = f"0.0.0.0 {domain}\n"
            if self._has_domain_in_file(HOSTS_PATH, domain) or self._has_domain_in_file(EXTRA_FILE, domain):
                raise ValueError(f"'{domain}' is already blocked.")

            with EXTRA_FILE.open("a", encoding="utf-8", newline="\n") as f:
                f.write(entry)

            if MERGED_FILE.exists():
                with MERGED_FILE.open("a", encoding="utf-8", newline="\n") as f:
                    f.write(entry)
            atomic_append_line(HOSTS_PATH, entry, backup=True)
            self._status(f"Domain '{domain}' added to custom block list")
            return domain

    def remove_domain(self, domain):
        domain = validate_domain(domain)
        if not os.access(str(HOSTS_PATH), os.W_OK):
            raise PermissionError("/etc/hosts is not writable. Please run with sudo.")

        with OperationLock():
            hosts_text = HOSTS_PATH.read_text(encoding="utf-8", errors="replace")
            extra_text = (
                EXTRA_FILE.read_text(encoding="utf-8", errors="replace")
                if EXTRA_FILE.exists() else ""
            )
            if not (self._has_domain_line(hosts_text, domain) or self._has_domain_line(extra_text, domain)):
                raise ValueError(f"The domain '{domain}' was not found in the block list.")

            def _strip_domain(fpath):
                if not fpath.exists():
                    return
                kept = []
                for line in fpath.read_text(encoding="utf-8", errors="replace").splitlines():
                    match = HOST_LINE_RE.match(line)
                    if not match:
                        kept.append(line)
                        continue
                    parts = line.split()
                    head, rest = parts[0], parts[1:]
                    filtered = [
                        tok for tok in rest
                        if tok.split("#", 1)[0].lower().rstrip(".") != domain
                    ]
                    if len(filtered) != len(rest):
                        if not filtered:
                            continue
                        kept.append(" ".join([head] + filtered))
                    else:
                        kept.append(line)
                atomic_write_text(fpath, "\n".join(kept) + "\n")

            _strip_domain(HOSTS_PATH)
            _strip_domain(EXTRA_FILE)
            if MERGED_FILE.exists():
                _strip_domain(MERGED_FILE)
            self._status(f"Domain '{domain}' has been unblocked.")

    @staticmethod
    def _has_domain_in_file(path, domain):
        """Streaming exact-domain check without loading large hosts files into memory."""
        path = Path(path)
        if not path.exists():
            return False
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if not HOST_LINE_RE.match(line):
                    continue
                for tok in line.split()[1:]:
                    if tok.split("#", 1)[0].lower().rstrip(".") == domain:
                        return True
        return False

    @classmethod
    def _has_domain_line(cls, text, domain):
        """Exact-domain check on an already-read text buffer."""
        for line in text.splitlines():
            if not HOST_LINE_RE.match(line):
                continue
            for tok in line.split()[1:]:
                if tok.split("#", 1)[0].lower().rstrip(".") == domain:
                    return True
        return False

    def stop(self):
        self._stop_flag = True


# ---------------------------------------------------------------------------
# GUI Application
# ---------------------------------------------------------------------------
class SavageBlockerApp:
    THEMES = {
        "dark": {
            "BG": "#1e1e2e",
            "FG": "#cdd6f4",
            "ACCENT": "#89b4fa",
            "BTN_BG": "#313244",
            "BTN_HOVER": "#45475a",
            "RED": "#f38ba8",
            "CARD_BG": "#2a2a3c",
            "LOG_BG": "#11111b",
            "MUTED": "#a6adc8",
        },
        "light": {
            "BG": "#f5f5f5",
            "FG": "#1e1e2e",
            "ACCENT": "#1e66f5",
            "BTN_BG": "#e0e0e0",
            "BTN_HOVER": "#d0d0d0",
            "RED": "#d20f39",
            "CARD_BG": "#ffffff",
            "LOG_BG": "#e8e8e8",
            "MUTED": "#5c6370",
        },
    }
    DEFAULT_GEOMETRY = "680x720"
    FONT_UI = ("TkDefaultFont",)
    FONT_MONO = ("TkFixedFont",)

    def __init__(self):
        _reload_tkinter()
        settings = self._load_settings()
        self._theme = settings.get("theme", "dark")
        if self._theme not in self.THEMES:
            self._theme = "dark"
        self._apply_theme()
        self._busy = False
        self._closing = False

        self.root = Tk()
        self.root.title("Savage Blocker")
        self.root.minsize(580, 640)
        geometry = settings.get("geometry") or self._load_legacy_geometry()
        if geometry:
            clamped = self._clamp_geometry(geometry)
            self.root.geometry(clamped)
            if "geometry" not in settings or clamped != geometry:
                settings["geometry"] = clamped
                self._save_settings(settings)
        else:
            self.root.geometry(self._default_geometry())
        try:
            self.root.wm_class("savage-blocker", "SavageBlocker")
            self.root.iconname("savage-blocker")
        except (TclError, AttributeError):
            pass
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<Destroy>", lambda _e: self._save_settings())

        self.engine = BlockerEngine(
            status_callback=self._safe_status,
            progress_callback=self._safe_progress,
        )
        self._build_ui()
        self._check_environment()

    # --- Persistent settings ------------------------------------------------

    def _load_settings(self):
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return {}
            geometry = data.get("geometry", "")
            if not isinstance(geometry, str) or not GEOMETRY_RE.match(geometry):
                data.pop("geometry", None)
            return data
        except (OSError, ValueError):
            return {}

    def _load_legacy_geometry(self):
        """Import the window size saved by the patched 2.0 install."""
        try:
            geometry = LEGACY_GEOMETRY_FILE.read_text(encoding="utf-8").strip()
            if GEOMETRY_RE.match(geometry):
                return geometry
        except OSError:
            pass
        return None

    def _default_geometry(self):
        """Pick a comfortable first-launch size based on the screen."""
        try:
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            w = min(1400, max(850, int(sw * 0.35)))
            h = min(1000, max(700, int(sh * 0.4)))
            return f"{w}x{h}"
        except TclError:
            return self.DEFAULT_GEOMETRY

    def _clamp_geometry(self, geometry):
        """Keep a saved window size/position on screen."""
        match = GEOMETRY_RE.match(geometry or "")
        if not match:
            return self._default_geometry()
        try:
            w, h, x, y = (int(v) for v in match.groups())
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            w = max(580, min(w, sw))
            h = max(640, min(h, sh))
            x = max(0, min(x, max(0, sw - w)))
            y = max(0, min(y, max(0, sh - h)))
            return f"{w}x{h}+{x}+{y}"
        except TclError:
            return geometry

    def _save_settings(self, settings=None):
        try:
            if settings is None:
                geometry = self.root.geometry()
                settings = {"theme": self._theme}
                if GEOMETRY_RE.match(geometry):
                    settings["geometry"] = geometry
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            atomic_write_text(SETTINGS_FILE, json.dumps(settings, indent=2) + "\n")
        except Exception as exc:
            log.debug("Could not save settings: %s", exc)

    def _apply_theme(self):
        for key, val in self.THEMES[self._theme].items():
            setattr(self, key, val)

    def _toggle_theme(self):
        if self._busy:
            return
        self._theme = "light" if self._theme == "dark" else "dark"
        self._apply_theme()
        self._save_settings()
        self.root.configure(bg=self.BG)
        self.main.destroy()
        self._build_ui()

    def _auto_update_enabled(self):
        return AUTO_UPDATE_PATH.exists()

    def _toggle_auto_update(self):
        if self._busy:
            return
        if self._auto_update_enabled():
            try:
                AUTO_UPDATE_PATH.unlink()
                if AUTO_UPDATE_CATS_FILE.exists():
                    AUTO_UPDATE_CATS_FILE.unlink()
                self._log("Monthly auto-update disabled")
            except Exception as exc:
                self._on_error(f"Failed to disable auto-update: {exc}")
                return
        else:
            if not is_linux():
                self._show_message("Unsupported", "Auto-update requires Linux with cron.", "warning")
                return
            if not check_root():
                self._show_message("Not Root", "Installing auto-update requires root privileges.", "warning")
                return
            dialog = CategoryDialog(
                self.root, self.BG, self.FG, self.ACCENT, self.BTN_BG, self.BTN_HOVER,
                self.CARD_BG, "#f9e2af" if self._theme == "dark" else "#df8e1d",
                muted=self.MUTED,
                title="Select categories for auto-update:",
                confirm_text="Save & Enable",
            )
            self.root.wait_window(dialog.dialog)
            if not dialog.result:
                return
            short_names = [SHORT_CAT_MAP[c] for c in dialog.result if c in SHORT_CAT_MAP]
            try:
                atomic_write_text(AUTO_UPDATE_CATS_FILE, "\n".join(short_names) + "\n")
                # Use stable installed paths so upgrades don't break the cron job.
                script_path = Path("/usr/bin/blocker_gui.py")
                python_path = Path("/usr/bin/python3")
                if not (script_path.exists() and python_path.exists()):
                    script_path = Path(os.path.abspath(__file__))
                    python_path = Path(sys.executable)
                args = " ".join(shlex.quote(c) for c in short_names)
                script = (
                    '#!/bin/sh\n'
                    f'exec "{python_path}" "{script_path}" --update {args}\n'
                )
                atomic_write_text(AUTO_UPDATE_PATH, script)
                AUTO_UPDATE_PATH.chmod(0o755)
                self._log("Monthly auto-update enabled")
            except Exception as exc:
                self._on_error(f"Failed to enable auto-update: {exc}")
                return
        self.main.destroy()
        self._build_ui()

    def _check_environment(self):
        if not is_linux():
            self._show_message(
                "Unsupported OS",
                "This tool is designed for Debian-based Linux systems.\n"
                "Some features may not work on other platforms.",
                "warning",
            )
        if is_linux() and not check_root():
            self._show_message(
                "Not Root",
                "This script should be run with sudo/root privileges\n"
                "to modify /etc/hosts.",
                "warning",
            )

    # --- UI construction ----------------------------------------------------

    def _build_ui(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        self.main = Frame(self.root, bg=self.BG)
        self.main.grid(row=0, column=0, sticky="nsew", padx=20, pady=20)
        self.main.columnconfigure(0, weight=1)

        header = Frame(self.main, bg=self.BG)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        header.columnconfigure(0, weight=1)

        title = Label(
            header,
            text="Savage Blocker",
            font=("TkDefaultFont", 20, "bold"),
            bg=self.BG, fg=self.ACCENT,
            anchor="center", justify="center",
        )
        title.grid(row=0, column=0, sticky="ew", pady=(0, 5))

        self._help_labels = []
        desc = (
            "This tool is more than just an ad-blocking tool. It is a privacy and security "
            "tool to block unwanted websites, ads, malware, and trackers at the DNS level.\n\n"
            "No blocklist catches every ad, use \"Add a Website to Block\" "
            "to block that domain right away. Run \"Update Block Lists\" once a month to stay current, "
            "or use the \"Enable Monthly Auto-Update\" to keep your system up-to-date."
        )
        subtitle = Label(
            header,
            text=desc,
            font=self.FONT_UI,
            bg=self.BG, fg=self.FG, justify="left", anchor="w", wraplength=1200,
        )
        subtitle.grid(row=1, column=0, sticky="ew")
        self._help_labels.append(subtitle)

        self._btn_frame = Frame(self.main, bg=self.BG)
        self._btn_frame.grid(row=2, column=0, sticky="ew")
        self._btn_frame.columnconfigure(0, weight=1)

        buttons = [
            (
                "Update Block Lists", self._on_update, self.ACCENT,
                "Download the latest blocklists and apply them to /etc/hosts. Choose which categories to block.",
            ),
            (
                "Add a Website to Block", self._on_add, self.FG,
                "Block a single domain right away by adding it to your custom block list.",
            ),
            (
                "Unblock a Website", self._on_remove, self.FG,
                "Remove a domain from your custom list and from the active hosts file.",
            ),
            (
                "Disable All Blocking", self._on_reset, self.RED,
                "Remove all downloaded blocklist rules and restore the default hosts file. "
                "Custom domains you added stay saved for the next update.",
            ),
        ]
        self._buttons = {}
        for i, (text, cmd, color, help_text) in enumerate(buttons):
            card = Frame(self._btn_frame, bg=self.CARD_BG, padx=12, pady=6)
            card.grid(row=i, column=0, sticky="ew", pady=4)
            card.columnconfigure(0, weight=1)
            btn = Button(
                card, text=text, command=cmd,
                font=("TkDefaultFont", 11, "bold"),
                bg=self.CARD_BG, fg=color,
                activebackground=self.BTN_HOVER, activeforeground=color,
                relief="flat", bd=0, padx=16, pady=6,
                anchor="w", cursor="hand2",
            )
            btn.grid(row=0, column=0, sticky="ew")
            help_label = Label(
                card, text=help_text,
                font=("TkDefaultFont", 9),
                bg=self.CARD_BG, fg=self.MUTED,
                justify="left", anchor="w", wraplength=1200,
            )
            help_label.grid(row=1, column=0, sticky="w", padx=(4, 8), pady=(0, 2))
            self._help_labels.append(help_label)
            self._buttons[text] = btn
        self.main.bind("<Configure>", self._update_help_wrap)
        self.root.after_idle(self._update_help_wrap)

        sep = Frame(self.main, bg=self.BTN_BG, height=1)
        sep.grid(row=3, column=0, sticky="ew", pady=(20, 10))

        status_frame = Frame(self.main, bg=self.BG)
        status_frame.grid(row=4, column=0, sticky="ew")
        status_frame.columnconfigure(0, weight=1)

        self._status_label = Label(
            status_frame, text="Ready",
            font=self.FONT_UI,
            bg=self.BG, fg=self.FG, anchor="w",
        )
        self._status_label.grid(row=0, column=0, sticky="ew")

        style = Style()
        style.configure(
            "TProgressbar", background=self.ACCENT, troughcolor=self.BTN_BG,
            bordercolor=self.BG, lightcolor=self.ACCENT, darkcolor=self.ACCENT,
        )

        self._progress = Progressbar(
            status_frame, mode="determinate",
            length=400, style="TProgressbar",
        )
        self._progress.grid(row=1, column=0, sticky="ew", pady=(5, 0))

        self.main.rowconfigure(5, weight=1)
        self._log_text = Text(
            self.main,
            font=self.FONT_MONO,
            bg=self.LOG_BG, fg=self.FG,
            insertbackground=self.FG,
            relief="flat", bd=0,
        )
        self._log_text.grid(row=5, column=0, sticky="nsew", pady=(10, 5))

        log_scroll = Scrollbar(self.main, orient="vertical", command=self._log_text.yview)
        log_scroll.grid(row=5, column=1, sticky="ns", pady=(10, 5))
        self._log_text.configure(yscrollcommand=log_scroll.set)

        bottom_frame = Frame(self.main, bg=self.BG)
        bottom_frame.grid(row=6, column=0, sticky="ew", pady=(10, 0))
        bottom_frame.columnconfigure(0, weight=1)
        bottom_frame.columnconfigure(1, weight=1)
        bottom_frame.columnconfigure(2, weight=1)

        self._control_buttons = {}

        theme_label = "Light" if self._theme == "dark" else "Dark"
        theme_card = Frame(bottom_frame, bg=self.CARD_BG, padx=12, pady=4)
        theme_card.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        theme_btn = Button(
            theme_card, text=f"Switch to {theme_label} mode", command=self._toggle_theme,
            font=self.FONT_UI,
            bg=self.CARD_BG, fg=self.FG,
            activebackground=self.BTN_HOVER, activeforeground=self.FG,
            relief="flat", bd=0, padx=12, pady=6, height=2,
            anchor="w", cursor="hand2",
        )
        theme_btn.pack(fill="x")
        self._control_buttons["theme"] = theme_btn

        auto_fg = self.ACCENT if self._auto_update_enabled() else self.FG
        auto_text = "Disable Monthly\nAuto-Update" if self._auto_update_enabled() else "Enable Monthly\nAuto-Update"
        auto_card = Frame(bottom_frame, bg=self.CARD_BG, padx=12, pady=4)
        auto_card.grid(row=0, column=1, sticky="ew", padx=5)
        auto_btn = Button(
            auto_card, text=auto_text, command=self._toggle_auto_update,
            font=self.FONT_UI,
            bg=self.CARD_BG, fg=auto_fg,
            activebackground=self.BTN_HOVER, activeforeground=auto_fg,
            relief="flat", bd=0, padx=12, pady=6, height=2,
            anchor="w", cursor="hand2",
        )
        auto_btn.pack(fill="x")
        self._control_buttons["auto"] = auto_btn

        exit_card = Frame(bottom_frame, bg=self.CARD_BG, padx=12, pady=4)
        exit_card.grid(row=0, column=2, sticky="ew", padx=(5, 0))
        exit_btn = Button(
            exit_card, text="Exit", command=self._on_close,
            font=self.FONT_UI,
            bg=self.CARD_BG, fg=self.FG,
            activebackground=self.BTN_HOVER, activeforeground=self.FG,
            relief="flat", bd=0, padx=12, pady=6, height=2,
            anchor="w", cursor="hand2",
        )
        exit_btn.pack(fill="x")

        self._log("Savage Blocker started")
        self._log(f"Platform: {platform.system()} {platform.release()}")
        if self._auto_update_enabled():
            self._log("Monthly auto-update is ENABLED")

    # --- Widget helpers (safe if widgets were destroyed) --------------------

    def _update_help_wrap(self, event=None):
        """Keep menu descriptions on one line when space allows; wrap on narrow windows."""
        try:
            width = event.width if event is not None and event.width > 50 else self.main.winfo_width()
            if width < 50:
                return
            wrap = max(320, width - 80)
            for lbl in getattr(self, "_help_labels", []):
                lbl.configure(wraplength=wrap)
        except TclError:
            pass

    def _widget_ok(self):
        try:
            return not self._closing and bool(self.root.winfo_exists())
        except TclError:
            return False

    def _log(self, msg):
        if not self._widget_ok():
            return
        try:
            ts = datetime.now().strftime("%H:%M:%S")
            self._log_text.insert("end", f"[{ts}] {msg}\n")
            self._log_text.see("end")
            self.root.update_idletasks()
        except TclError:
            pass

    def _on_status(self, msg):
        if not self._widget_ok():
            return
        try:
            self._status_label.configure(text=msg)
        except TclError:
            return
        self._log(msg)

    def _on_progress(self, value, msg=""):
        if not self._widget_ok():
            return
        try:
            self._progress["value"] = value
            if msg:
                self._status_label.configure(text=msg)
            self.root.update_idletasks()
        except TclError:
            pass

    def _safe_status(self, msg):
        if self._widget_ok():
            self.root.after(0, self._on_status, msg)

    def _safe_progress(self, value, msg=""):
        if self._widget_ok():
            self.root.after(0, self._on_progress, value, msg)

    def _set_busy(self, busy):
        self._busy = busy
        state = "disabled" if busy else "normal"
        for btn in list(self._buttons.values()) + list(self._control_buttons.values()):
            try:
                btn.configure(state=state)
            except TclError:
                pass

    def _run_in_thread(self, target, args=(), on_success=None):
        self._set_busy(True)
        self._progress["value"] = 0
        t = threading.Thread(
            target=self._thread_wrapper,
            args=(target, args, on_success),
            daemon=True,
        )
        t.start()

    def _thread_wrapper(self, target, args, on_success):
        result = None
        error = None
        try:
            result = target(*args)
        except Exception as exc:
            error = str(exc)
            log.error(error)
        finally:
            # Release the busy state before any result dialog enters wait_window.
            if self._widget_ok():
                self.root.after(0, lambda: self._set_busy(False))
        if error is not None:
            if self._widget_ok():
                self.root.after(0, lambda m=error: self._on_error(m))
        elif on_success and self._widget_ok():
            self.root.after(0, lambda: on_success(result))

    def _on_error(self, msg):
        self._log(f"ERROR: {msg}")
        if self._widget_ok():
            self._show_message("Error", msg, "error")

    def _on_close(self):
        self._closing = True
        self.engine.stop()
        self._save_settings()
        try:
            self.root.destroy()
        except TclError:
            pass

    # --- Menu actions -------------------------------------------------------

    def _on_update(self):
        if self._busy:
            return
        dialog = CategoryDialog(
            self.root, self.BG, self.FG, self.ACCENT, self.BTN_BG, self.BTN_HOVER,
            self.CARD_BG, "#f9e2af" if self._theme == "dark" else "#df8e1d",
            muted=self.MUTED,
        )
        self.root.wait_window(dialog.dialog)
        if dialog.result:
            self._run_in_thread(
                self.engine.update_blocklists,
                (dialog.result,),
                on_success=self._show_update_success,
            )

    def _on_add(self):
        if self._busy:
            return
        dialog = InputDialog(
            self.root, "Add a Website to Block",
            "Enter the domain name to block (e.g., example.com):",
            self.BG, self.FG, self.ACCENT, self.BTN_BG, self.BTN_HOVER, self.CARD_BG,
            "#f9e2af" if self._theme == "dark" else "#df8e1d",
        )
        self.root.wait_window(dialog.dialog)
        if dialog.result:
            self._run_in_thread(
                self.engine.add_domain,
                (dialog.result,),
                on_success=self._show_add_success,
            )

    def _show_add_success(self, domain):
        self._on_status(
            f"Done: Domain '{domain}' added to the block list and applied to /etc/hosts."
        )

    def _on_remove(self):
        if self._busy:
            return
        dialog = InputDialog(
            self.root, "Unblock a Website",
            "Enter the domain name to unblock (e.g., example.com):",
            self.BG, self.FG, self.ACCENT, self.BTN_BG, self.BTN_HOVER, self.CARD_BG,
            "#f9e2af" if self._theme == "dark" else "#df8e1d",
        )
        self.root.wait_window(dialog.dialog)
        if dialog.result:
            domain = dialog.result.strip().lower()
            self._log(f"Removing '{domain}' from block lists. Please wait...")
            self._status_label.configure(text=f"Removing '{domain}'...")
            self._run_in_thread(
                self.engine.remove_domain,
                (domain,),
                on_success=lambda _r: self._show_remove_success(domain),
            )

    def _show_update_success(self, summary):
        if not summary or summary.get("cancelled"):
            return
        failed = summary.get("failed") or []
        if failed:
            self._on_status(
                f"WARNING: Applied {summary['domains']} domains, but {len(failed)} source(s) failed."
            )
            for item in failed:
                self._log(f"  Failed source: {item}")
        else:
            self._on_status(
                f"Done: Block lists updated ({summary['domains']} domains). "
                "Run this tool monthly to stay up-to-date with the latest block lists."
            )

    def _show_remove_success(self, domain):
        self._on_status(f"Done: The domain '{domain}' has been unblocked.")

    def _on_reset(self):
        if self._busy:
            return
        if not self._show_message(
            "Confirm Reset",
            "This removes all downloaded blocklist rules and resets /etc/hosts to default.\n\n"
            "Custom domains you added are kept and will return on the next update.\n\n"
            "Are you sure?",
            "question",
        ):
            return
        self._run_in_thread(
            self.engine.reset_hosts,
            (),
            on_success=lambda _r: self._show_reset_success(),
        )

    def _show_reset_success(self):
        self._on_status(
            "Done: Website blocking has been disabled. Your hosts file has been reset. "
            "Custom domains you added are saved and will be re-applied on the next update."
        )

    def _show_message(self, title, message, mode="info", parent=None):
        warning_fg = "#f9e2af" if self._theme == "dark" else "#df8e1d"
        d = MessageDialog(
            parent or self.root, title, message, mode,
            self.BG, self.FG, self.ACCENT, self.BTN_BG, self.BTN_HOVER,
            self.CARD_BG, self.RED, warning_fg,
        )
        (parent or self.root).wait_window(d.dialog)
        return d.result

    def run(self):
        self.root.mainloop()


# ---------------------------------------------------------------------------
# Custom dialogs
# ---------------------------------------------------------------------------
def _place_dialog(dialog, parent):
    """Center a dialog over its parent while keeping it fully on screen."""
    dialog.maxsize(max(320, dialog.winfo_screenwidth()), max(240, dialog.winfo_screenheight()))
    dialog.update_idletasks()
    sw = dialog.winfo_screenwidth()
    sh = dialog.winfo_screenheight()
    w = min(dialog.winfo_reqwidth(), max(320, sw - 40))
    h = min(dialog.winfo_reqheight(), max(240, sh - 40))
    try:
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        x = px + (pw - w) // 2
        y = py + (ph - h) // 2
    except TclError:
        x = (sw - w) // 2
        y = (sh - h) // 2
    x = max(0, min(x, max(0, sw - w)))
    y = max(0, min(y, max(0, sh - h)))
    dialog.geometry(f"{w}x{h}+{x}+{y}")


class MessageDialog:
    def __init__(self, parent, title, message, mode="info", bg="#1e1e2e", fg="#cdd6f4", accent="#89b4fa", btn_bg="#313244", btn_hover="#45475a", card_bg="#2a2a3c", red="#f38ba8", warning_fg="#f9e2af"):
        _reload_tkinter()
        self.card_bg = card_bg
        self.dialog = Toplevel(parent)
        self.dialog.title(title)
        self.dialog.configure(bg=bg)
        self.dialog.resizable(False, False)
        self.result = None
        self.dialog.transient(parent)
        self.dialog.grab_set()

        if mode == "error":
            title_fg = red
        elif mode == "warning":
            title_fg = warning_fg
        else:
            title_fg = accent

        w = Frame(self.dialog, bg=bg, padx=20, pady=20)
        w.pack(fill="both", expand=True)

        Label(
            w, text=title,
            font=("TkDefaultFont", 12, "bold"),
            bg=bg, fg=title_fg,
        ).pack(anchor="w")

        sep = Frame(w, bg=btn_bg, height=1)
        sep.pack(fill="x", pady=(10, 15))

        Label(
            w, text=message,
            font=("TkDefaultFont", 10),
            bg=bg, fg=fg, justify="left", wraplength=560,
        ).pack(anchor="w")

        btn_frame = Frame(w, bg=bg)
        btn_frame.pack(pady=(20, 0))

        if mode == "question":
            no_card = Frame(btn_frame, bg=self.card_bg, padx=12, pady=4)
            no_card.pack(side="left", padx=(0, 10))
            Button(
                no_card, text="Cancel",
                font=("TkDefaultFont", 10),
                bg=self.card_bg, fg=fg,
                activebackground=btn_hover, activeforeground=fg,
                relief="flat", bd=0, padx=20, pady=6,
                cursor="hand2",
                command=lambda: self._finish(False),
            ).pack(fill="x")

            yes_card = Frame(btn_frame, bg=self.card_bg, padx=12, pady=4)
            yes_card.pack(side="left")
            Button(
                yes_card, text="Yes, Reset",
                font=("TkDefaultFont", 10),
                bg=self.card_bg, fg=accent,
                activebackground=btn_hover, activeforeground=accent,
                relief="flat", bd=0, padx=20, pady=6,
                cursor="hand2",
                command=lambda: self._finish(True),
            ).pack(fill="x")
        else:
            ok_card = Frame(btn_frame, bg=self.card_bg, padx=12, pady=4)
            ok_card.pack()
            Button(
                ok_card, text="OK",
                font=("TkDefaultFont", 10),
                bg=self.card_bg, fg=accent,
                activebackground=btn_hover, activeforeground=accent,
                relief="flat", bd=0, padx=20, pady=6,
                cursor="hand2",
                command=self._finish,
            ).pack(fill="x")

        self.dialog.bind("<Escape>", lambda _e: self._finish())
        _place_dialog(self.dialog, parent)

    def _finish(self, result=None):
        if result is not None:
            self.result = result
        self.dialog.destroy()


class CategoryDialog:
    def __init__(self, parent, bg, fg, accent, btn_bg, btn_hover, card_bg="#2a2a3c", warning_fg="#f9e2af", title="Select categories to block:", confirm_text="Start Blocking", muted="#a6adc8"):
        _reload_tkinter()
        self.card_bg = card_bg
        self.warning_fg = warning_fg
        self.dialog = Toplevel(parent)
        self.dialog.title("Select Categories")
        self.dialog.configure(bg=bg)
        self.dialog.resizable(True, False)
        self.result = None
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self.bg = bg
        self.fg = fg
        self.accent = accent
        self.btn_bg = btn_bg
        self.btn_hover = btn_hover
        self.muted = muted

        w = Frame(self.dialog, bg=bg, padx=20, pady=20)
        w.pack(fill="both", expand=True)
        w.columnconfigure(0, weight=1)

        Label(
            w, text=title,
            font=("TkDefaultFont", 14, "bold"),
            bg=bg, fg=accent, justify="left", anchor="w",
        ).grid(row=0, column=0, sticky="w", pady=(0, 5))

        intro = Label(
            w,
            text="Choose the categories to download and apply to /etc/hosts.",
            font=("TkDefaultFont", 9),
            bg=bg, fg=muted, justify="left", anchor="w", wraplength=1400,
        )
        intro.grid(row=1, column=0, sticky="w", pady=(0, 15))
        self._help_labels = [intro]

        self.vars = {}
        default_cats = list(SHORT_CAT_MAP.keys())
        for i, cat in enumerate(default_cats):
            var = BooleanVar(value=True)
            self.vars[cat] = var

            card = Frame(w, bg=self.card_bg, padx=12, pady=6)
            card.grid(row=2 + i, column=0, sticky="ew", pady=3)
            card.columnconfigure(0, weight=1)

            cb = Checkbutton(
                card, text=cat, variable=var,
                font=("TkDefaultFont", 11, "bold"),
                bg=self.card_bg, fg=fg,
                selectcolor=btn_bg,
                activebackground=self.card_bg, activeforeground=fg,
                relief="flat", bd=0, anchor="w", cursor="hand2",
            )
            cb.grid(row=0, column=0, sticky="ew")
            desc = Label(
                card, text=CATEGORY_DESCRIPTIONS.get(cat, ""),
                font=("TkDefaultFont", 9),
                bg=self.card_bg, fg=muted,
                justify="left", anchor="w", wraplength=1400,
            )
            desc.grid(row=1, column=0, sticky="w", padx=(24, 8), pady=(0, 2))
            self._help_labels.append(desc)

        btn_frame = Frame(w, bg=bg)
        btn_frame.grid(row=2 + len(default_cats), column=0, sticky="ew", pady=(20, 0))
        btn_frame.columnconfigure(0, weight=1)
        btn_frame.columnconfigure(1, weight=1)

        cancel_card = Frame(btn_frame, bg=self.card_bg, padx=12, pady=4)
        cancel_card.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        Button(
            cancel_card, text="Cancel",
            font=("TkDefaultFont", 10),
            bg=self.card_bg, fg=fg,
            activebackground=btn_hover, activeforeground=fg,
            relief="flat", bd=0, padx=12, pady=6, height=2,
            anchor="w", cursor="hand2",
            command=self.dialog.destroy,
        ).pack(fill="x")

        confirm_card = Frame(btn_frame, bg=self.card_bg, padx=12, pady=4)
        confirm_card.grid(row=0, column=1, sticky="ew", padx=(5, 0))
        Button(
            confirm_card, text=confirm_text,
            font=("TkDefaultFont", 10, "bold"),
            bg=self.card_bg, fg=accent,
            activebackground=btn_hover, activeforeground=accent,
            relief="flat", bd=0, padx=12, pady=6, height=2,
            anchor="w", cursor="hand2",
            command=self._on_confirm,
        ).pack(fill="x")

        w.bind("<Configure>", self._update_wrap)
        self.dialog.after_idle(self._update_wrap)
        self.dialog.bind("<Escape>", lambda _e: self.dialog.destroy())
        _place_dialog(self.dialog, parent)

    def _update_wrap(self, event=None):
        """Keep category descriptions on one line when space allows; wrap on narrow dialogs."""
        try:
            width = event.width if event is not None and event.width > 50 else self.dialog.winfo_width()
            if width < 50:
                return
            wrap = max(320, width - 90)
            for lbl in getattr(self, "_help_labels", []):
                lbl.configure(wraplength=wrap)
        except TclError:
            pass

    def _on_confirm(self):
        self.result = [cat for cat, var in self.vars.items() if var.get()]
        if not self.result:
            d = MessageDialog(
                self.dialog, "No Selection", "Please select at least one category.",
                "warning", self.bg, self.fg, self.accent, self.btn_bg,
                self.btn_hover, self.card_bg, "#f38ba8", self.warning_fg,
            )
            self.dialog.wait_window(d.dialog)
            return
        self.dialog.destroy()


class InputDialog:
    def __init__(self, parent, title, prompt, bg, fg, accent, btn_bg, btn_hover, card_bg="#2a2a3c", warning_fg="#f9e2af"):
        _reload_tkinter()
        self.card_bg = card_bg
        self.warning_fg = warning_fg
        self.dialog = Toplevel(parent)
        self.dialog.title(title)
        self.dialog.configure(bg=bg)
        self.dialog.resizable(False, False)
        self.result = None
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self.bg = bg
        self.fg = fg
        self.accent = accent
        self.btn_bg = btn_bg
        self.btn_hover = btn_hover

        w = Frame(self.dialog, bg=bg, padx=20, pady=20)
        w.pack(fill="both", expand=True)

        Label(
            w, text=prompt,
            font=("TkDefaultFont", 10),
            bg=bg, fg=fg,
        ).pack(anchor="w", pady=(0, 10))

        entry_card = Frame(w, bg=self.card_bg, padx=10, pady=6)
        entry_card.pack(fill="x", pady=(0, 15))

        self.entry = Entry(
            entry_card, font=("TkDefaultFont", 11),
            bg=self.card_bg, fg=fg,
            insertbackground=fg,
            relief="flat", bd=0,
        )
        self.entry.pack(fill="x")
        self.entry.focus_set()

        btn_frame = Frame(w, bg=bg)
        btn_frame.pack()

        cancel_card = Frame(btn_frame, bg=self.card_bg, padx=12, pady=4)
        cancel_card.pack(side="left", padx=(0, 10))
        Button(
            cancel_card, text="Cancel",
            font=("TkDefaultFont", 10),
            bg=self.card_bg, fg=fg,
            activebackground=btn_hover, activeforeground=fg,
            relief="flat", bd=0, padx=20, pady=6,
            cursor="hand2",
            command=self.dialog.destroy,
        ).pack(fill="x")

        ok_card = Frame(btn_frame, bg=self.card_bg, padx=12, pady=4)
        ok_card.pack(side="left")
        Button(
            ok_card, text="OK",
            font=("TkDefaultFont", 10),
            bg=self.card_bg, fg=accent,
            activebackground=btn_hover, activeforeground=accent,
            relief="flat", bd=0, padx=20, pady=6,
            cursor="hand2",
            command=self._on_ok,
        ).pack(fill="x")

        self.dialog.bind("<Return>", lambda e: self._on_ok())
        self.dialog.bind("<Escape>", lambda e: self.dialog.destroy())
        _place_dialog(self.dialog, parent)

    def _on_ok(self):
        val = self.entry.get().strip()
        if not val:
            d = MessageDialog(
                self.dialog, "Empty", "Please enter a domain.", "warning",
                self.bg, self.fg, self.accent, self.btn_bg,
                self.btn_hover, self.card_bg, "#f38ba8", self.warning_fg,
            )
            self.dialog.wait_window(d.dialog)
            return
        self.result = val
        self.dialog.destroy()


# ---------------------------------------------------------------------------
# CLI fallback
# ---------------------------------------------------------------------------
def cli_main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Savage Blocker - Block ads, malware, and more."
    )
    parser.add_argument(
        "--update", "-u", nargs="*", metavar="CATEGORY",
        help="Update blocklists for given categories (default: all). "
             "Options: " + ", ".join(LONG_CAT_MAP),
    )
    parser.add_argument("--add", "-a", metavar="DOMAIN", help="Add a domain to block")
    parser.add_argument("--remove", "-r", metavar="DOMAIN", help="Remove a domain from block")
    parser.add_argument("--reset", action="store_true", help="Disable all blocking")
    parser.add_argument("--setup", action="store_true", help="Create data directory and files")
    parser.add_argument("--gui", action="store_true", help="Launch GUI")
    args = parser.parse_args()

    _init_logging()
    if not is_linux():
        print("Warning: This tool is designed for Debian-based Linux.")

    engine = BlockerEngine(
        status_callback=lambda m: print(f"[*] {m}"),
        progress_callback=lambda v, m: print(f"[{v}%] {m}"),
    )

    try:
        engine.ensure_dirs()
        log.info("Savage Blocker CLI started")

        if args.setup:
            print("Setup complete. Directory and files created.")
        elif args.add:
            domain = engine.add_domain(args.add)
            print(f"Added '{domain}' to block list and applied to /etc/hosts.")
        elif args.remove:
            domain = validate_domain(args.remove)
            engine.remove_domain(domain)
            print(f"Removed '{domain}' from block list.")
        elif args.reset:
            engine.reset_hosts()
            print("Blocking disabled. Hosts file reset.")
        elif args.update is not None:
            invalid = [c for c in args.update if c not in LONG_CAT_MAP]
            if invalid:
                parser.error(
                    f"Unknown categories: {', '.join(invalid)}. "
                    f"Valid options: {', '.join(LONG_CAT_MAP)}"
                )
            categories = [LONG_CAT_MAP[c] for c in args.update] if args.update else list(
                BLOCKLIST_SOURCES.keys()
            )
            summary = engine.update_blocklists(categories)
            if summary and summary.get("failed"):
                print("Warning: failed sources: " + ", ".join(summary["failed"]))
            else:
                print("Done.")
        elif args.gui:
            check_dependencies()
            log.info("Savage Blocker GUI started from CLI")
            app = SavageBlockerApp()
            app.run()
        else:
            parser.print_help()
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


def check_dependencies():
    if sys.version_info < (3, 6):
        print("Error: Python 3.6 or later is required.")
        sys.exit(1)
    if Tk is None:
        print("Error: python3-tk is required for the GUI (sudo apt-get install python3-tk).")
        sys.exit(1)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    if len(sys.argv) > 1:
        cli_main()
        return

    _init_logging()
    check_dependencies()

    if not is_linux():
        print("Warning: This tool is designed for Debian-based Linux.\n")

    BlockerEngine().ensure_dirs()
    log.info("Savage Blocker started")
    try:
        app = SavageBlockerApp()
        app.run()
    except Exception:
        log.exception("Unhandled error in Savage Blocker GUI")
        raise


if __name__ == "__main__":
    main()
