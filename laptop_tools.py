"""AinV Ai laptop diagnose/control for AinV Solution desktop (original code).

Whitelist only: structured actions parsed by the assistant, never arbitrary
commands and never anything from Gemini output. Destructive actions require
confirm=True from an explicit in-chat "haan". Delete goes to Recycle Bin on
Windows. System folders are refused.
"""
import os, platform, re, shutil, socket, subprocess, urllib.request, urllib.parse

IS_WIN = platform.system().lower().startswith("win")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WIN else 0
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._\-]{0,60}$")
_SYSTEM_DIRS = ("c:\\windows", "c:\\program files", "c:\\program files (x86)",
                "c:\\programdata", "/etc", "/usr", "/bin", "/sbin", "/boot", "/system")
# Official download pages only: AinV Ai may open these in the browser after
# the user's in-chat confirmation. Arbitrary URLs are refused here even if
# the chat layer asks, so a model reply can never send the user anywhere.
_OFFICIAL_DOMAINS = ("videolan.org", "google.com", "mozilla.org", "7-zip.org",
                     "notepad-plus-plus.org", "obsproject.com", "zoom.us",
                     "anydesk.com", "teamviewer.com", "rarlab.com",
                     "code.visualstudio.com", "python.org", "git-scm.com",
                     "whatsapp.com", "telegram.org", "microsoft.com")


def _run(cmd, timeout=20):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           creationflags=NO_WINDOW)
        return (r.stdout or "") + (r.stderr or ""), r.returncode
    except Exception as e:
        return str(e), -1


def _ps(script, timeout=25):
    return _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], timeout)


def _gb(n):
    return round(n / (1024 ** 3), 1)


def diagnose():
    out = {"os": platform.system() + " " + platform.release(),
           "cpu_cores": os.cpu_count() or 0, "top": [], "notes": []}
    home = os.path.expanduser("~")
    try:
        du = shutil.disk_usage(home)
        out["disk"] = {"total_gb": _gb(du.total), "free_gb": _gb(du.free),
                       "used_pct": round(du.used * 100 / du.total) if du.total else 0}
        if out["disk"]["used_pct"] >= 90:
            out["notes"].append("The disk is almost full; that can be a big reason for slowness.")
    except Exception:
        out["disk"] = {}
    if IS_WIN:
        script = (
            "$os=Get-CimInstance Win32_OperatingSystem;"
            "$cpu=(Get-CimInstance Win32_Processor|Measure-Object LoadPercentage -Average).Average;"
            "$bat=Get-CimInstance Win32_Battery|Select-Object -First 1;"
            "Write-Output (\"RAM_TOTAL=\"+[math]::Round($os.TotalVisibleMemorySize/1MB,1));"
            "Write-Output (\"RAM_FREE=\"+[math]::Round($os.FreePhysicalMemory/1MB,1));"
            "Write-Output (\"CPU=\"+$cpu);"
            "if($bat){Write-Output (\"BATTERY=\"+$bat.EstimatedChargeRemaining)};"
            "Get-Process|Sort-Object CPU -Descending|Select-Object -First 6|"
            "ForEach-Object{Write-Output (\"PROC=\"+$_.ProcessName+\"|\"+[math]::Round($_.CPU)+\"|\"+[math]::Round($_.WorkingSet64/1MB))};"
            "Write-Output (\"STARTUP=\"+@(Get-CimInstance Win32_StartupCommand).Count)"
        )
        txt, _ = _ps(script)
        for line in txt.splitlines():
            if line.startswith("RAM_TOTAL="):
                out["ram_total_gb"] = float(line[10:] or 0)
            elif line.startswith("RAM_FREE="):
                out["ram_free_gb"] = float(line[9:] or 0)
            elif line.startswith("CPU="):
                try: out["cpu_pct"] = int(float(line[4:] or 0))
                except Exception: pass
            elif line.startswith("BATTERY="):
                out["battery_pct"] = line[8:].strip()
            elif line.startswith("STARTUP="):
                out["startup_count"] = line[8:].strip()
            elif line.startswith("PROC="):
                p = line[5:].split("|")
                if len(p) == 3:
                    out["top"].append({"name": p[0], "cpu_s": p[1], "ram_mb": p[2]})
    else:
        try:
            out["load"] = [round(x, 2) for x in os.getloadavg()]
        except Exception:
            pass
        try:
            mem = {}
            for line in open("/proc/meminfo"):
                k, v = line.split(":", 1)
                mem[k] = int(v.split()[0]) * 1024
            out["ram_total_gb"] = _gb(mem.get("MemTotal", 0))
            out["ram_free_gb"] = _gb(mem.get("MemAvailable", 0))
        except Exception:
            pass
        txt, _ = _run(["ps", "-eo", "comm,%cpu,rss", "--sort=-%cpu"])
        for line in txt.splitlines()[1:7]:
            p = line.split()
            if len(p) >= 3:
                # process names may contain spaces: rss/cpu are the last two
                out["top"].append({"name": " ".join(p[:-2]), "cpu_pct": p[-2],
                                    "ram_mb": round(int(p[-1]) / 1024)})
    if out.get("ram_total_gb") and out.get("ram_free_gb") is not None:
        used = out["ram_total_gb"] - out["ram_free_gb"]
        out["ram_used_pct"] = round(used * 100 / out["ram_total_gb"]) if out["ram_total_gb"] else 0
        if out["ram_used_pct"] >= 85:
            out["notes"].append("RAM is heavily used; closing some programs will make the laptop faster.")
    if out.get("cpu_pct", 0) >= 85:
        out["notes"].append("CPU load is high; the programs above are using the most load.")
    if not out["notes"]:
        out["notes"].append("No big bottleneck found; CPU/RAM/disk look normal.")
    return out


def app_check(name):
    name = str(name or "").strip()
    if not _NAME_RE.match(name):
        return {"ok": False, "message": "Tell me the clear app name, for example: check why Chrome is not opening."}
    proc = name.replace(" ", "").lower()
    out = {"app": name, "running": False, "errors": []}
    if IS_WIN:
        txt, _ = _ps("Get-Process -Name '%s*' -ErrorAction SilentlyContinue | "
                     "ForEach-Object { Write-Output ($_.ProcessName+'|'+$_.Id+'|'+[math]::Round($_.WorkingSet64/1MB)) }" % proc)
        out["processes"] = [l for l in txt.splitlines() if "|" in l][:5]
        out["running"] = bool(out["processes"])
        txt, _ = _ps("Get-WinEvent -FilterHashtable @{LogName='Application';Level=2;StartTime=(Get-Date).AddDays(-2)} "
                     "-MaxEvents 40 -ErrorAction SilentlyContinue | "
                     "Where-Object { $_.ProviderName -match '%s' -or $_.Message -match '%s' } | "
                     "Select-Object -First 3 | ForEach-Object { Write-Output ($_.TimeCreated.ToString('dd-MM HH:mm')+' '+$_.ProviderName) }" % (proc, proc))
        out["errors"] = [l.strip() for l in txt.splitlines() if l.strip()][:3]
        txt, _ = _run(["where", proc])
        out["installed_path"] = txt.splitlines()[0].strip() if txt.strip() else ""
    else:
        txt, _ = _run(["pgrep", "-af", proc])
        out["processes"] = txt.splitlines()[:5]
        out["running"] = bool(out["processes"])
        out["installed_path"] = shutil.which(proc) or ""
    if out["running"]:
        out["message"] = name + " is running (process found). If it is not visible on screen it may be hung; shall I close and reopen it?"
    elif out.get("installed_path"):
        out["message"] = name + " is installed but not running. Shall I open it and check?"
    else:
        out["message"] = name + " was not found on this laptop. Check the name, or shall I install it (I will confirm first)?"
    if out["errors"]:
        out["message"] += " Errors for it were also found in the last 2 days: " + "; ".join(out["errors"])
    return out


def network_check():
    out = {}
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        out["ip"] = s.getsockname()[0]
        s.close()
    except Exception:
        out["ip"] = ""
    if IS_WIN:
        txt, _ = _ps("$c=Get-NetIPConfiguration|Where-Object{$_.IPv4DefaultGateway}|Select-Object -First 1;"
                     "Write-Output ('GW='+$c.IPv4DefaultGateway.NextHop);"
                     "Write-Output ('IF='+$c.InterfaceAlias);"
                     "$w=netsh wlan show interfaces; $w|Select-String 'SSID|Signal'|ForEach-Object{Write-Output $_.Line.Trim()}")
        for line in txt.splitlines():
            if line.startswith("GW="): out["gateway"] = line[3:].strip()
            elif line.startswith("IF="): out["interface"] = line[3:].strip()
            elif line.lower().startswith("ssid"): out["ssid"] = line.split(":", 1)[-1].strip()
            elif line.lower().startswith("signal"): out["signal"] = line.split(":", 1)[-1].strip()
    else:
        txt, _ = _run(["ip", "route", "show", "default"])
        m = re.search(r"default via (\S+) dev (\S+)", txt or "")
        if m:
            out["gateway"], out["interface"] = m.group(1), m.group(2)
    for host, key in ((out.get("gateway"), "gateway_ms"), ("8.8.8.8", "internet_ms")):
        if host:
            cmd = ["ping", "-n", "1", "-w", "1200", host] if IS_WIN else ["ping", "-c", "1", "-W", "2", host]
            txt, _ = _run(cmd, timeout=5)
            m = re.search(r"time[=<]([0-9.]+)\s*ms", txt or "")
            out[key] = float(m.group(1)) if m else -1
    out["message"] = ("The network looks fine." if out.get("internet_ms", -1) >= 0
                      else "Ping to the internet failed; check Wi-Fi/router.")
    return out


def _safe_path(path):
    p = os.path.abspath(os.path.expanduser(str(path or "").strip().strip('"')))
    low = p.lower().replace("/", "\\") if IS_WIN else p.lower()
    if len(p) <= 3 or p == os.path.expanduser("~"):
        return None, "I will not delete this location; it is system/home."
    for d in _SYSTEM_DIRS:
        dd = d if IS_WIN else d
        if low == dd or low.startswith(dd + ("\\" if IS_WIN else "/")):
            return None, "System folders cannot be deleted; blocked for safety."
    return p, ""


def _desktop_dir():
    home = os.path.expanduser("~")
    for cand in (os.path.join(home, "OneDrive", "Desktop"),
                 os.path.join(home, "Desktop")):
        if os.path.isdir(cand):
            return cand
    return os.path.join(home, "Desktop")


def _user_file_path(target):
    """Resolve a user file request inside Desktop/Documents/Downloads/home."""
    home = os.path.expanduser("~")
    raw = str(target or "").strip().strip('"')
    low = raw.lower()
    for word, folder in (("desktop", _desktop_dir()),
                         ("documents", os.path.join(home, "Documents")),
                         ("downloads", os.path.join(home, "Downloads"))):
        if low.startswith(word + "/") or low.startswith(word + "\\"):
            raw = os.path.join(folder, os.path.basename(raw))
            break
    if not os.path.dirname(raw):
        return os.path.join(_desktop_dir(), os.path.basename(raw))
    p = os.path.abspath(os.path.expanduser(raw))
    allowed = [os.path.abspath(x) for x in
               (_desktop_dir(), os.path.join(home, "Documents"),
                os.path.join(home, "Downloads"), home)]
    if any(p == a or p.startswith(a + os.sep) for a in allowed):
        return p
    return None


def do_action(action, target, confirm=False, content=""):
    action = str(action or "").strip().lower()
    target = str(target or "").strip()
    if action not in ("install", "uninstall", "download", "delete", "open", "kill",
                      "write_file", "mkdir", "open_url"):
        return {"ok": False, "message": "This task is not in my allowed list."}
    if action in ("install", "uninstall", "delete", "kill", "open_url") and confirm is not True:
        return {"ok": False, "need_confirm": True,
                "message": "Please say yes in chat first, then I will do it."}
    if action in ("install", "uninstall"):
        if not _NAME_RE.match(target):
            return {"ok": False, "message": "Tell me the clear software name."}
        if not IS_WIN or not shutil.which("winget"):
            return {"ok": False, "message": "winget was not found on this laptop, so auto install/uninstall is not possible. Update Windows App Installer and try again."}
        verb = "install" if action == "install" else "uninstall"
        txt, code = _run(["winget", verb, "--name", target, "--accept-source-agreements",
                          "--accept-package-agreements", "--disable-interactivity"], timeout=600)
        tail = "\n".join((txt or "").splitlines()[-4:])
        return {"ok": code == 0,
                "message": (target + (" installed." if action == "install" else " uninstalled.")
                            if code == 0 else "The task did not complete. " + tail +
                            "\nIf Windows asked for admin (UAC) permission, you will need to press Yes.")}
    if action == "open_url":
        u = urllib.parse.urlparse(target)
        host = (u.hostname or "").lower()
        if u.scheme != "https" or not any(host == d or host.endswith("." + d)
                                           for d in _OFFICIAL_DOMAINS):
            return {"ok": False, "message": "I can only open official download pages of known software, so I did not open this link: " + target}
        try:
            if IS_WIN:
                os.startfile(target)  # noqa - opens default browser
            else:
                subprocess.Popen(["xdg-open", target],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"ok": True, "message": "Official download page opened in the browser: " + target +
                    " Download the setup from there and run it; if Windows asks for admin (UAC) permission, you will need to press Yes."}
        except Exception as e:
            return {"ok": False, "message": "The browser could not be opened: " + str(e)}
    if action == "download":
        u = urllib.parse.urlparse(target)
        if u.scheme not in ("http", "https") or not u.netloc:
            return {"ok": False, "message": "Give a full http/https link for the download."}
        name = os.path.basename(u.path) or "download.bin"
        dest_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, name)
        try:
            total = 0
            with urllib.request.urlopen(target, timeout=60) as r, open(dest + ".part", "wb") as f:
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    f.write(chunk); total += len(chunk)
            os.replace(dest + ".part", dest)
            return {"ok": True, "path": dest, "bytes": total,
                    "message": "Downloaded: " + dest + " (" + str(round(total / 1024)) + " KB)"}
        except Exception as e:
            return {"ok": False, "message": "Download failed: " + str(e)}
    if action in ("write_file", "mkdir"):
        p = _user_file_path(target)
        if not p:
            return {"ok": False, "message": "I can only create files on the Desktop, in Documents, Downloads or your home folder."}
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if action == "mkdir":
                os.makedirs(p, exist_ok=True)
                return {"ok": True, "path": p, "message": "Folder created: " + p}
            if os.path.splitext(p)[1].lower() not in (".txt", ".md", ".csv", ".log", ".json"):
                return {"ok": False, "message": "I can create text files (.txt, .md, .csv, .log, .json) only."}
            data = str(content or "")[:100000]
            with open(p, "w", encoding="utf-8") as f:
                f.write(data)
                f.flush(); os.fsync(f.fileno())
            with open(p, "r", encoding="utf-8") as f:
                back = f.read()
            size = os.path.getsize(p)
            if back != data or size != len(data.encode("utf-8")):
                return {"ok": False, "path": p, "bytes": size,
                        "message": "File was created but the content could not be verified: " + p}
            msg = "File created: " + p + " (" + str(size) + " bytes)"
            if data:
                msg += " with content: " + data[:120]
            return {"ok": True, "path": p, "bytes": size, "content": back,
                    "message": msg}
        except Exception as e:
            return {"ok": False, "message": "The file could not be created: " + str(e)}
    if action == "delete":
        if not os.path.dirname(target.strip().strip('"')):
            home = os.path.expanduser("~")
            for folder in (_desktop_dir(), os.path.join(home, "Downloads"),
                           os.path.join(home, "Documents")):
                cand = os.path.join(folder, os.path.basename(target.strip().strip('"')))
                if os.path.exists(cand):
                    target = cand
                    break
        p, err = _safe_path(target)
        if err:
            return {"ok": False, "message": err}
        if not os.path.exists(p):
            return {"ok": False, "message": "This file/folder was not found: " + p}
        if IS_WIN:
            esc = p.replace("'", "''")
            txt, code = _ps("$s=New-Object -ComObject Shell.Application;"
                            "$f=$s.Namespace(0).ParseName('%s');"
                            "if($f){$f.InvokeVerb('delete');Write-Output 'OK'}else{Write-Output 'FAIL'}" % esc)
            if "OK" in txt:
                return {"ok": True, "message": "Sent to Recycle Bin: " + p + " (it can be restored from there)"}
            return {"ok": False, "message": "Delete failed: " + p}
        trash = os.path.join(os.path.expanduser("~"), ".local", "share", "Trash", "files")
        os.makedirs(trash, exist_ok=True)
        dest = os.path.join(trash, os.path.basename(p))
        if os.path.exists(dest):
            dest += "." + str(os.getpid())
        shutil.move(p, dest)
        return {"ok": True, "message": "Sent to Trash: " + p}
    if action == "open":
        if os.path.exists(os.path.expanduser(target)):
            p = os.path.abspath(os.path.expanduser(target))
            if IS_WIN:
                os.startfile(p)  # noqa
            else:
                _run(["xdg-open", p], timeout=5)
            return {"ok": True, "message": "Opened: " + p}
        if not _NAME_RE.match(target):
            return {"ok": False, "message": "Tell me the clear app or file name/path."}
        proc = target.replace(" ", "").lower()
        if IS_WIN:
            txt, code = _ps("Start-Process '%s'" % proc.replace("'", ""))
            return {"ok": code == 0, "message": target + " opened." if code == 0 else target + " did not open; check the name."}
        exe = shutil.which(proc)
        if not exe:
            return {"ok": False, "message": target + " was not found on this laptop."}
        subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True, "message": target + " opened."}
    if action == "kill":
        if not _NAME_RE.match(target):
            return {"ok": False, "message": "Tell me the clear program name."}
        proc = target.replace(" ", "").lower()
        if proc in ("explorer", "winlogon", "csrss", "lsass", "system", "ainview", "netvora"):
            return {"ok": False, "message": "This is a system/AinV Solution program; I will not close it."}
        if IS_WIN:
            txt, code = _run(["taskkill", "/IM", proc + ".exe", "/F"])
            return {"ok": code == 0, "message": target + " closed." if code == 0 else target + " did not close, or it was not running."}
        txt, code = _run(["pkill", "-f", proc])
        return {"ok": code == 0, "message": target + " closed." if code == 0 else target + " did not close, or it was not running."}
    return {"ok": False, "message": "I did not understand."}
