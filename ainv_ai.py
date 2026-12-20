"""AinV Ai - standalone laptop app (individual).

Standalone AinV Ai: own window (chat + Live Voice + Full Control),
own Desktop/Start shortcut, system tray icon (Open / Quit),
Ctrl+Alt+A global hotkey. Separate process: closing AinV Solution does not
close AinV Ai and vice versa. Data/key/Site Vault are shared.
Same safety rules: confirm before delete/send/payment/install,
STOP always works.
"""
import os, platform, socket, sys, threading

AI_INSTANCE_PORT = 47823   # AinV Solution uses 47821 - alag, dono sath chal sakte hain
HOTKEY = "Ctrl+Alt+A"
_lock = None
_window = None
_tray = None
_quitting = False

def _single_instance():
    """True if first AinV Ai; else focus the open AinV Ai window."""
    global _lock
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", AI_INSTANCE_PORT)); s.listen(1)
    except OSError:
        s.close()
        if platform.system() == "Windows":
            try:
                import ctypes
                hwnd = ctypes.windll.user32.FindWindowW(None, "AinV Ai")
                if hwnd:
                    ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                    ctypes.windll.user32.SetForegroundWindow(hwnd)
            except Exception:
                pass
        return False
    _lock = s
    return True

def show_window():
    if _window is not None:
        try:
            _window.show(); _window.restore()
        except Exception:
            pass

def quit_app():
    global _quitting
    _quitting = True
    try:
        if _tray is not None: _tray.stop()
    except Exception:
        pass
    if _window is not None:
        try: _window.destroy()
        except Exception: pass
    try:
        import app as _ainview
        if getattr(_ainview, "TEMPORARY", False):
            _ainview._temp_mode.wipe_temp_dir(_ainview.TEMP_DIR)
    except Exception:
        pass
    os._exit(0)

def _tray_icon_image():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (11, 59, 46, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([8, 8, 56, 56], outline=(212, 160, 23, 255), width=4)
    d.ellipse([26, 26, 38, 38], fill=(94, 234, 212, 255))
    return img

def start_tray():
    """System tray: Open AinV Ai / Quit. pystray na ho to plainly skip -
    window phir bhi chalti hai, band karne par app band hoti hai."""
    global _tray
    try:
        import pystray
    except Exception:
        return None
    menu = pystray.Menu(
        pystray.MenuItem("Open AinV Ai", lambda icon, item: show_window(), default=True),
        pystray.MenuItem("Quit AinV Ai", lambda icon, item: quit_app()))
    _tray = pystray.Icon("AinV Ai", _tray_icon_image(), "AinV Ai", menu)
    threading.Thread(target=_tray.run, daemon=True).start()
    return _tray

def start_hotkey():
    """Ctrl+Alt+A global hotkey (Windows RegisterHotKey). Fail ho to
    shortcut/tray se khulna phir bhi kaam karta hai."""
    if platform.system() != "Windows":
        return False
    def loop():
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            MOD_ALT, MOD_CONTROL, VK_A = 0x0001, 0x0002, 0x41
            if not user32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT, VK_A):
                return
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312:  # WM_HOTKEY
                    show_window()
        except Exception:
            pass
    threading.Thread(target=loop, daemon=True).start()
    return True

def run():
    global _window
    if not _single_instance():
        return
    import app as ainview
    from http.server import ThreadingHTTPServer
    ainview.db().close()
    server = ThreadingHTTPServer(("127.0.0.1", 0), ainview.H)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        import webview
    except Exception:
        msg = ("The AinV Ai window could not open. Microsoft Edge WebView2 "
               "Runtime is needed - install it and run AinV Ai again: "
               "https://developer.microsoft.com/microsoft-edge/webview2/")
        if platform.system() == "Windows":
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, msg, "AinV Ai", 0x10)
            except Exception:
                print(msg)
        else:
            print(msg)
        server.shutdown(); return
    tray = start_tray()
    start_hotkey()
    _ws = ainview.load_window_state("ainv-ai", 420, 640)
    _window = webview.create_window(
        "AinV Ai", "http://127.0.0.1:%d/ai" % port,
        width=_ws["width"], height=_ws["height"],
        x=_ws.get("x"), y=_ws.get("y"), min_size=(360, 480))
    ainview.watch_window_state("ainv-ai", _window)
    def on_closing():
        # Tray hai to band karna = tray mein chhupna (Ai chalti rehti hai);
        # asal band tray ke Quit se. Tray nahi to window band = app band.
        if tray is not None and not _quitting:
            _window.hide()
            return False
        return True
    try:
        _window.events.closing += on_closing
    except Exception:
        pass
    try:
        # Alag WebView profile (dono window sath khul saken); key/vault/
        # learned backend shared_prefs se sync hote hain, data wohi hai.
        webview.start(private_mode=False,
                      storage_path=os.path.join(ainview.DATA_DIR, "webview-ai"))
    finally:
        server.shutdown()

if __name__ == "__main__":
    run()
