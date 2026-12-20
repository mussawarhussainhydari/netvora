#!/usr/bin/env python3
"""AinV Solution Temporary Mode.

Colleague ke laptop par AnyDesk se chalane ke liye: PIN ke baghair nahi
khulta, saara data ek temporary folder mein rehta hai (normal
%APPDATA%\\AinView, Site Vault, saved devices, snapshots, reports wahan
nahi likhe jate), aur band karne par temporary folder delete ho jata hai.

PIN kabhi plain nahi rakha jata: sirf PBKDF2 hash (salt ke saath).
PIN teen tareeqon se aa sakta hai:
  1. Normal mode mein Settings se PIN set kiya ho to us ka hash normal
     data folder ki temp_pin.json mein rehta hai; usi laptop par
     --temporary chalane par wohi PIN lagega.
  2. AINVIEW_TEMP_PIN_HASH env / --pin-hash=<hash> se pehle se set hash.
  3. Doosre laptop par pehli dafa khulne par Mussawar khud session PIN
     set karega (AnyDesk par); hash sirf memory mein rehta hai aur
     band karne par khatam. Lock karne ke baad wohi PIN lagega.

Chal rahi EXE khud ko reliably delete nahi kar sakti (Windows file lock
rakhta hai), is liye "band karke file delete" ek chhoti helper .bat
banati hai jo AinV Solution band hone ke baad EXE aur khud ko delete karti hai.
"""
import hashlib, hmac, os, secrets, shutil, subprocess, sys, tempfile, threading

TEMP_PREFIX = "ainview-temp-"


def enabled(argv=None, env=None):
    argv = list(sys.argv if argv is None else argv)
    env = os.environ if env is None else env
    if any(a in ("--temporary", "--temp") for a in argv):
        return True
    return str(env.get("AINVIEW_TEMPORARY", "")).strip() in ("1", "true", "yes")


def make_temp_dir():
    return tempfile.mkdtemp(prefix=TEMP_PREFIX)


def wipe_temp_dir(path):
    """Sirf apna banaya hua ainview-temp-* folder delete karo, aur kuch nahi."""
    if not path:
        return False
    base = os.path.basename(os.path.abspath(path))
    if not base.startswith(TEMP_PREFIX):
        return False
    shutil.rmtree(path, ignore_errors=True)
    return not os.path.exists(path)


def hash_pin(pin, salt=None):
    pin = str(pin or "")
    if len(pin) < 4:
        raise ValueError("PIN must be at least 4 characters.")
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"),
                             bytes.fromhex(salt), 200_000)
    return "pbkdf2$%s$%s" % (salt, dk.hex())


def verify_pin(pin, stored):
    try:
        kind, salt, want = str(stored or "").split("$", 2)
        if kind != "pbkdf2":
            return False
        got = hash_pin(pin, salt).split("$", 2)[2]
        return hmac.compare_digest(got, want)
    except Exception:
        return False


class PinGate:
    """Server-side gate: unlock hue baghair API band rehti hai."""

    def __init__(self, pin_hash=""):
        self.pin_hash = pin_hash or ""
        self.unlocked = False
        self.attempts = 0
        self._lock = threading.Lock()

    @property
    def pin_set(self):
        return bool(self.pin_hash)

    def set_pin(self, pin, confirm):
        with self._lock:
            if self.pin_set:
                return {"ok": False, "error": "PIN is already set."}
            if str(pin) != str(confirm):
                return {"ok": False, "error": "Enter the same PIN both times."}
            try:
                self.pin_hash = hash_pin(pin)
            except ValueError as e:
                return {"ok": False, "error": str(e)}
            self.unlocked = True
            return {"ok": True}

    def unlock(self, pin):
        with self._lock:
            if not self.pin_set:
                return {"ok": False, "error": "Set a PIN first."}
            if verify_pin(pin, self.pin_hash):
                self.unlocked = True
                self.attempts = 0
                return {"ok": True}
            self.attempts += 1
            return {"ok": False, "error": "Wrong PIN."}

    def lock(self):
        with self._lock:
            self.unlocked = False
        return {"ok": True}

    def status(self):
        return {"temporary": True, "pin_set": self.pin_set,
                "unlocked": self.unlocked}


def pin_hash_from_args(argv=None, env=None):
    argv = list(sys.argv if argv is None else argv)
    env = os.environ if env is None else env
    for a in argv:
        if a.startswith("--pin-hash="):
            return a.split("=", 1)[1].strip()
    return str(env.get("AINVIEW_TEMP_PIN_HASH", "")).strip()


def delete_helper_bat(exe_path):
    """Helper .bat ka text: AinV Solution band hone ka wait, phir EXE + khud delete."""
    return ("@echo off\r\n"
            "rem AinV Solution Temporary Mode: delete file after closing\r\n"
            "ping -n 4 127.0.0.1 >nul\r\n"
            "del /f /q \"%s\" >nul 2>&1\r\n"
            "del /f /q \"%%~f0\" >nul 2>&1\r\n" % exe_path)


def launch_delete_helper(exe_path, work_dir=None):
    """Windows par helper .bat bana kar chala do. Chal rahi EXE khud ko
    delete nahi kar sakti, is liye ye alag chhoti file kaam karti hai."""
    if not exe_path or not os.path.exists(exe_path):
        return {"ok": False, "message": "EXE file not found. Please delete it yourself."}
    folder = work_dir or os.path.dirname(os.path.abspath(exe_path))
    bat = os.path.join(folder, "AinV-Solution-Temporary-Delete.bat")
    try:
        with open(bat, "w", encoding="utf-8", newline="") as f:
            f.write(delete_helper_bat(os.path.abspath(exe_path)))
    except Exception as e:
        return {"ok": False, "message": "Could not create delete helper: %s" % e}
    if sys.platform.startswith("win"):
        try:
            subprocess.Popen(["cmd", "/c", bat],
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            return {"ok": False, "message": "Delete helper did not run: %s" % e}
        return {"ok": True, "message": "The AinV Solution file will be deleted after closing."}
    return {"ok": True, "message": "Delete helper created: %s (will run on Windows)." % bat}
