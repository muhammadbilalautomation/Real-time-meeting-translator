"""Optional short integration check of the actual Start button path."""

import sys
import time

import main


sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
main.messagebox.showerror = lambda title, detail: print(f"ERROR {title}: {detail}", flush=True)

app = main.TranslatorApp()
app.withdraw()
try:
    for _ in range(100):
        if not app.winfo_exists():
            raise RuntimeError("The desktop window closed during device discovery")
        app.update()
        if all(app.routes.get(menu.get()) for menu in app.selectors.values()):
            break
        time.sleep(0.1)
    print("routes:", {name: item.get() for name, item in app.selectors.items()}, flush=True)
    app._start()
    for _ in range(300):
        if not app.winfo_exists():
            raise RuntimeError("The desktop window closed during the live check")
        app.update()
        if all(state == "Connected" for state in app.channel_state.values()):
            break
        time.sleep(0.1)
    print("running:", app.running, "channels:", app.channel_state, flush=True)
finally:
    app._stop()
    if app.winfo_exists():
        app.destroy()
