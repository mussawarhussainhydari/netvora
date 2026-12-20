"""AinV Ai Full Control mode (Phase 1, laptop/Windows) for AinV Solution.

Screen dekh kar ek action: screenshot -> Gemini vision (user ki apni key,
JS side se) -> model sirf EK action JSON deta hai -> yahan whitelist se
validate ho kar execute hota hai. Model se arbitrary shell/command kabhi
nahi chalti. Delete/send/payment/install/uninstall par confirm lazmi.
Site Vault passwords is module tak kabhi nahi aate.
"""
import base64, io, platform, re, threading

IS_WIN = platform.system().lower().startswith("win")
MAX_STEPS = 15
ACTIONS = ("click", "double_click", "right_click", "type", "key", "scroll",
           "open_app", "wait", "done", "ask")
_KEYS = {
    "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B,
    "backspace": 0x08, "delete": 0x2E, "space": 0x20,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74,
    "f6": 0x75, "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79,
    "f11": 0x7A, "f12": 0x7B,
}
_DANGER_RE = re.compile(
    r"delete|remove|uninstall|install|send|bhejo|payment|pay\b|buy|purchase|"
    r"transfer|format|shutdown|restart|sign ?out|log ?out", re.I)
_APP_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._\-]{0,60}$")

_lock = threading.Lock()
_session = {"active": False, "stopped": True, "steps": 0, "log": [],
            "last_pos": None, "task": ""}


def start(task=""):
    with _lock:
        _session.update(active=True, stopped=False, steps=0, log=[],
                        last_pos=None, task=str(task or "")[:300])
    return {"ok": True, "max_steps": MAX_STEPS}


def stop(reason="user"):
    with _lock:
        _session["stopped"] = True
        _session["active"] = False
        _session["log"].append("STOP (%s)" % reason)
    return {"ok": True, "log": list(_session["log"])}


def status():
    with _lock:
        return {"active": _session["active"], "stopped": _session["stopped"],
                "steps": _session["steps"], "max_steps": MAX_STEPS,
                "log": list(_session["log"]), "task": _session["task"]}


def screen_size():
    if IS_WIN:
        try:
            import ctypes
            u = ctypes.windll.user32
            return int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1))
        except Exception:
            pass
    return 1920, 1080


def capture_screenshot():
    """PNG base64 + size. Windows: PIL ImageGrab (EXE mein pillow hai)."""
    if not IS_WIN:
        return {"ok": False, "message": "Full Control is only on the laptop (Windows). "
                "This mode will not run on the phone."}
    try:
        from PIL import ImageGrab
        img = ImageGrab.grab()
        # Gemini ko bhejne ke liye size chhota, coordinates 0-1000 normalized
        img.thumbnail((1280, 1280))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        w, h = screen_size()
        return {"ok": True, "image": base64.b64encode(buf.getvalue()).decode(),
                "mime": "image/png", "width": w, "height": h}
    except Exception as e:
        return {"ok": False, "message": "Could not take a screenshot: %s" % e}


def _clamp(v, lo, hi):
    try:
        return max(lo, min(hi, float(v)))
    except Exception:
        return lo


def validate_action(raw, width=None, height=None):
    """Model ke JSON ko whitelist action mein badlo. Coordinates 0-1000."""
    if not isinstance(raw, dict):
        return None, "I could not understand the model's reply."
    act = str(raw.get("action") or "").strip().lower()
    if act not in ACTIONS:
        return None, "This action is not in the allowed list: %s" % act
    w, h = width or screen_size()[0], height or screen_size()[1]
    out = {"action": act,
           "reason": str(raw.get("reason") or "")[:200],
           "target": str(raw.get("target") or "")[:200]}
    if act in ("click", "double_click", "right_click", "scroll"):
        nx = _clamp(raw.get("x", 500), 0, 1000)
        ny = _clamp(raw.get("y", 500), 0, 1000)
        out["x"] = int(nx / 1000.0 * (w - 1))
        out["y"] = int(ny / 1000.0 * (h - 1))
        out["nx"], out["ny"] = nx, ny
    if act == "scroll":
        out["amount"] = int(_clamp(raw.get("amount", -5), -20, 20)) or -5
    if act == "type":
        out["text"] = str(raw.get("text") or "")[:500]
        if not out["text"]:
            return None, "The text to type is empty."
    if act == "key":
        _raw_keys = raw.get("keys") or raw.get("key") or ""
        if isinstance(_raw_keys, (list, tuple)):
            _raw_keys = "+".join(str(k) for k in _raw_keys)
        keys = [k.strip().lower() for k in str(_raw_keys).split("+")]
        keys = [k for k in keys if k]
        for k in keys:
            if k not in _KEYS and not (len(k) == 1 and k.isalnum()):
                return None, "This key is not allowed: %s" % k
        if not keys or len(keys) > 3:
            return None, "I could not understand the key."
        out["keys"] = keys
    if act == "open_app":
        name = str(raw.get("app") or raw.get("target") or "").strip()
        if not _APP_RE.match(name):
            return None, "No clear app name was found."
        out["app"] = name
    if act in ("done", "ask"):
        out["message"] = str(raw.get("message") or "")[:500]
    blob = " ".join(str(out.get(k, "")) for k in ("reason", "target", "text", "app"))
    out["dangerous"] = bool(_DANGER_RE.search(blob)) or act == "key" and \
        out.get("keys") == ["delete"]
    return out, ""


# --- Windows input (ctypes SendInput, koi nayi dependency nahi) ---
def _win_input(kind, x=0, y=0, data=0, vk=0, unicode_char=None, key_up=False):
    import ctypes
    from ctypes import wintypes
    MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE = 0x0001, 0x8000
    flags = {"move": MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE,
             "left_down": 0x0002, "left_up": 0x0004,
             "right_down": 0x0008, "right_up": 0x0010,
             "wheel": 0x0800}
    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]
    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]
    class INPUT(ctypes.Structure):
        class _U(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]
    inp = INPUT()
    if kind in flags:
        w, h = screen_size()
        inp.type = 0
        inp.u.mi.dx = int(x * 65535 / max(w - 1, 1)) if kind == "move" else 0
        inp.u.mi.dy = int(y * 65535 / max(h - 1, 1)) if kind == "move" else 0
        inp.u.mi.mouseData = data & 0xFFFFFFFF
        inp.u.mi.dwFlags = flags[kind]
    else:
        inp.type = 1
        if unicode_char is not None:
            inp.u.ki.wScan = ord(unicode_char)
            inp.u.ki.dwFlags = 0x0004 | (0x0002 if key_up else 0)  # UNICODE|KEYUP
        else:
            inp.u.ki.wVk = vk
            inp.u.ki.dwFlags = 0x0002 if key_up else 0
    return ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))


KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004


def unicode_input_specs(text):
    """Har character ke liye (wScan, dwFlags) down+up jora.

    .40 laptop test: alag alag SendInput calls se "AinV Ai test OK"
    "AinV KKKKKKKKKK" ban gaya (space ke baad har char aakhri char).
    Is liye saare events EK batch array mein bheje jate hain, har char
    KEYEVENTF_UNICODE ke saath taake layout/lowercase/space ka masla na ho.
    Surrogate pairs (emoji wagera) UTF-16 units mein jate hain.
    """
    specs = []
    for ch in str(text):
        if ch == "\n":
            specs.append((0, _KEYS["enter"], 0))       # wVk enter down
            specs.append((0, _KEYS["enter"], KEYEVENTF_KEYUP))
            continue
        units = ch.encode("utf-16-le", "surrogatepass")
        for i in range(0, len(units), 2):
            scan = units[i] | (units[i + 1] << 8)
            specs.append((scan, 0, KEYEVENTF_UNICODE))
            specs.append((scan, 0, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    return specs


def _send_unicode_text(text):
    """Saara text ek hi SendInput batch mein. Return: bheje gaye events."""
    import ctypes
    from ctypes import wintypes
    specs = unicode_input_specs(text)
    if not specs:
        return 0

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.c_void_p)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]

    class INPUT(ctypes.Structure):
        class _U(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    arr = (INPUT * len(specs))()
    for inp, (scan, vk, flags) in zip(arr, specs):
        inp.type = 1  # INPUT_KEYBOARD
        inp.u.ki.wVk = vk
        inp.u.ki.wScan = scan
        inp.u.ki.dwFlags = flags
        inp.u.ki.time = 0
        inp.u.ki.dwExtraInfo = None
    sent = ctypes.windll.user32.SendInput(
        len(specs), arr, ctypes.sizeof(INPUT))
    return int(sent)


def _clipboard_api():
    """ctypes prototypes ke saath clipboard API.

    ROOT CAUSE (.43 fail): restype set nahi tha, ctypes default c_int
    (32-bit) hai. 64-bit Windows par GlobalAlloc/GetClipboardData ke
    HANDLE truncate ho jate thay, SetClipboardData fail hota tha,
    _paste_text chup chaap False deta tha aur unicode fallback chal
    kar 'AinV KKKKKKKKKK' likh deta tha. Ab har handle c_void_p hai.
    """
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
    k.GlobalAlloc.restype = ctypes.c_void_p
    k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [ctypes.c_void_p]
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]
    k.GlobalFree.restype = ctypes.c_void_p
    k.GlobalFree.argtypes = [ctypes.c_void_p]
    u.OpenClipboard.argtypes = [ctypes.c_void_p]
    u.GetClipboardData.restype = ctypes.c_void_p
    u.GetClipboardData.argtypes = [wintypes.UINT]
    u.SetClipboardData.restype = ctypes.c_void_p
    u.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    u.MapVirtualKeyW.restype = wintypes.UINT
    u.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    return u, k


def _clipboard_read(u, k):
    import ctypes, time
    for _ in range(10):
        if u.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return None
    try:
        h = u.GetClipboardData(13)  # CF_UNICODETEXT
        if not h:
            return None
        p = k.GlobalLock(h)
        if not p:
            return None
        try:
            return ctypes.wstring_at(p)
        finally:
            k.GlobalUnlock(h)
    finally:
        u.CloseClipboard()


def _clipboard_write(u, k, text):
    import ctypes, time
    data = (str(text) + "\0").encode("utf-16-le")
    h = k.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
    if not h:
        return False
    p = k.GlobalLock(h)
    if not p:
        k.GlobalFree(h)
        return False
    ctypes.memmove(p, data, len(data))
    k.GlobalUnlock(h)
    for _ in range(10):
        if u.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        k.GlobalFree(h)
        return False
    try:
        u.EmptyClipboard()
        if not u.SetClipboardData(13, h):
            k.GlobalFree(h)
            return False
        h = None  # ab clipboard ki malkiat hai, free nahi karna
        return True
    finally:
        u.CloseClipboard()


def _send_key_batch(vks):
    """Keys ek hi SendInput batch mein, scan codes ke saath.

    Pehle Ctrl+V chaar alag SendInput calls mein wScan=0 ke saath jata
    tha; kuch apps scan code ke baghair shortcut nahi pehchanti.
    Return: bheje gaye events.
    """
    import ctypes
    from ctypes import wintypes
    u, _k = _clipboard_api()

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.c_void_p)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]

    class INPUT(ctypes.Structure):
        class _U(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    specs = [(vk, 0) for vk in vks] + \
            [(vk, KEYEVENTF_KEYUP) for vk in reversed(vks)]
    arr = (INPUT * len(specs))()
    for inp, (vk, flags) in zip(arr, specs):
        inp.type = 1
        inp.u.ki.wVk = vk
        inp.u.ki.wScan = u.MapVirtualKeyW(vk, 0)  # MAPVK_VK_TO_VSC
        inp.u.ki.dwFlags = flags
    return int(u.SendInput(len(specs), arr, ctypes.sizeof(INPUT)))


def _paste_text(text):
    """Clipboard paste: likho, read-back verify karo, phir Ctrl+V.

    Return (ok, error). Koi silent fail nahi: wajah step log mein ayegi.
    """
    import time
    try:
        u, k = _clipboard_api()
    except Exception as e:
        return False, "clipboard api: %s" % e
    old = _clipboard_read(u, k)
    if not _clipboard_write(u, k, text):
        return False, "clipboard write failed"
    if _clipboard_read(u, k) != str(text):
        return False, "clipboard verify failed"
    sent = _send_key_batch([_KEYS["ctrl"], ord("V")])
    if sent < 4:
        return False, "ctrl+v sent %d/4" % sent
    time.sleep(0.3)
    if old is not None:
        try:
            _clipboard_write(u, k, old)
        except Exception:
            pass
    return True, ""


def vk_input_specs(text):
    """ASCII text ke liye (vk, shift) list; non-ASCII par None.

    Unicode SendInput is laptop par garble hota hai, is liye fallback
    asal virtual keys hain (Notepad jaisi apps inhein hamesha leti hain).
    """
    specs = []
    for ch in str(text):
        if ch == "\n":
            specs.append((_KEYS["enter"], False))
        elif ch == " ":
            specs.append((0x20, False))
        elif ch.isascii() and ch.isalnum():
            specs.append((ord(ch.upper()), ch.isupper()))
        elif ch in ".,-_/\\:;@#()[]":
            specs.append((ord(ch), False))  # OEM keys, best effort
        else:
            return None
    return specs


def _send_vk_text(text):
    specs = vk_input_specs(text)
    if not specs:
        return 0
    sent = 0
    for vk, shift in specs:
        keys = ([_KEYS["shift"], vk] if shift else [vk])
        sent += _send_key_batch(keys)
    return sent


def type_text_win(text, sender=None, paster=None, vk_sender=None):
    """Clipboard paste primary (verify ke saath); VK keys fallback;
    unicode aakhri fallback. Method + paste error result mein hota hai
    taake step log se pata chale asal mein kya hua."""
    paster = paster or _paste_text
    paste_error = ""
    try:
        r = paster(text)
        ok, paste_error = r if isinstance(r, tuple) else (bool(r), "")
        if ok:
            return {"ok": True, "method": "clipboard", "events": 4}
    except Exception as e:
        paste_error = str(e)
    vk_sender = vk_sender or _send_vk_text
    specs = vk_input_specs(text)
    if specs:
        try:
            sent = vk_sender(text)
        except Exception:
            sent = 0
        expected = sum(4 if sh else 2 for _vk, sh in specs)
        if sent >= expected:
            return {"ok": True, "method": "vk", "events": sent,
                    "paste_error": paste_error}
    sender = sender or _send_unicode_text
    expected = len(unicode_input_specs(text))
    try:
        sent = sender(text)
    except Exception:
        sent = 0
    if sent >= expected and expected:
        return {"ok": True, "method": "unicode", "events": sent,
                "paste_error": paste_error}
    return {"ok": False, "method": "none", "events": sent,
            "paste_error": paste_error,
            "message": "Typing could not be sent to the laptop."}


def _mouse_pos():
    if not IS_WIN:
        return None
    try:
        import ctypes
        from ctypes import wintypes
        p = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
        return (p.x, p.y)
    except Exception:
        return None


def key_vk(k):
    """Key name -> Windows virtual-key code. NOTE: _KEYS.get(k, ord(k))
    evaluates ord() eagerly, so 'ctrl' crashed with ord() length error."""
    k = str(k).strip().lower()
    if k in _KEYS:
        return _KEYS[k]
    if len(k) == 1 and k.isalnum():
        return ord(k.upper())
    raise ValueError("This key is not allowed: %s" % k)


def _execute_win(a):
    act = a["action"]
    if act in ("click", "double_click", "right_click", "scroll"):
        _win_input("move", a["x"], a["y"])
        import time; time.sleep(0.15)
    if act == "click":
        _win_input("left_down"); _win_input("left_up")
    elif act == "double_click":
        for _ in range(2):
            _win_input("left_down"); _win_input("left_up")
    elif act == "right_click":
        _win_input("right_down"); _win_input("right_up")
    elif act == "scroll":
        _win_input("wheel", data=a["amount"] * 120)
    elif act == "type":
        r = type_text_win(a["text"])
        if not r.get("ok"):
            return r
        a["type_method"] = r.get("method", "")
        if r.get("paste_error"):
            a["paste_error"] = r["paste_error"]
    elif act == "key":
        vks = [key_vk(k) for k in a["keys"]]
        for vk in vks:
            _win_input("key", vk=vk)
        for vk in reversed(vks):
            _win_input("key", vk=vk, key_up=True)
    elif act == "open_app":
        import laptop_tools
        r = laptop_tools.do_action("open", a["app"])
        if not r.get("ok"):
            return r
    return {"ok": True}


def execute(raw, confirm=False, executor=None):
    """Ek action chalao. executor tests ke liye inject hota hai."""
    with _lock:
        if _session["stopped"] or not _session["active"]:
            return {"ok": False, "stopped": True,
                    "message": "Full Control is off. Press Start first."}
        if _session["steps"] >= MAX_STEPS:
            _session["stopped"] = True; _session["active"] = False
            return {"ok": False, "stopped": True,
                    "message": "Step limit (%d) reached; I have stopped." % MAX_STEPS}
    a, err = validate_action(raw)
    if err:
        return {"ok": False, "message": err}
    if a["action"] in ("done", "ask"):
        with _lock:
            _session["log"].append("%s: %s" % (a["action"], a.get("message", "")))
            if a["action"] == "done":
                _session["active"] = False; _session["stopped"] = True
        return {"ok": True, "action": a, "done": a["action"] == "done",
                "ask": a["action"] == "ask", "message": a.get("message", "")}
    if a["dangerous"] and confirm is not True:
        return {"ok": False, "need_confirm": True, "action": a,
                "message": "This is a sensitive task (%s). Shall I do it? Say yes and I will."
                           % (a["target"] or a["reason"] or a["action"])}
    # User ne mouse khud hilaya to control wapas user ka
    pos = _mouse_pos()
    with _lock:
        last = _session["last_pos"]
    if pos and last and executor is None:
        if abs(pos[0] - last[0]) > 40 or abs(pos[1] - last[1]) > 40:
            stop("mouse user ne hilaya")
            return {"ok": False, "stopped": True,
                    "message": "You moved the mouse, so control is back with you. I have stopped."}
    if executor is not None:
        r = executor(a)
    elif not IS_WIN:
        return {"ok": False, "message": "Full Control is only on the laptop (Windows)."}
    else:
        try:
            r = _execute_win(a)
        except Exception as e:
            return {"ok": False, "message": "The action could not be done: %s" % e}
    if not r.get("ok"):
        return {"ok": False, "message": r.get("message", "The action failed.")}
    shown = (a.get("text", "")[:80] + " [" + a.get("type_method", "?") + "]") if a["action"] == "type" else \
        (a.get("target") or a.get("app") or a.get("text", "")[:40])
    label = a["action"] + (" (%s,%s)" % (a["x"], a["y"]) if "x" in a else "") + \
        (": " + shown if shown else "")
    with _lock:
        _session["steps"] += 1
        _session["log"].append(label)
        _session["last_pos"] = _mouse_pos()
        steps = _session["steps"]
    return {"ok": True, "action": a, "steps": steps, "log_entry": label,
            "message": "Done: " + label}
