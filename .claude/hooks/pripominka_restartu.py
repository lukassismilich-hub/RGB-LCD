"""Hook Stop: kdyz aplikace na pozadi bezi se starsi verzi kodu, nez je na disku,
Claude to na konci prace uzivateli rekne (jednou pro kazdou verzi kodu).

Stejna logika jako okno nastaveni: stav.json["kod"] < config.code_stamp()
(cas posledni zmeny *.py bez souboru jen pro okno - UI_ONLY).
Aplikace nebezi (stav.json starsi nez 60 s) = nic.
"""
import ast
import glob
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MARK = os.path.join(ROOT, ".claude", "hooks", ".pripomenuto")


def ui_only():
    """UI_ONLY z config.py bez importu (import by tahal numpy a dalsi moduly)."""
    try:
        tree = ast.parse(open(os.path.join(ROOT, "config.py"), encoding="utf-8").read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "UI_ONLY" for t in node.targets):
                return set(ast.literal_eval(node.value))
    except Exception:
        pass
    return set()


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    except Exception:
        data = {}
    if data.get("stop_hook_active"):
        return 0
    try:
        with open(os.path.join(ROOT, "stav.json"), encoding="utf-8") as f:
            stav = json.load(f)
    except Exception:
        return 0
    if time.time() - float(stav.get("cas") or 0) > 60:
        return 0  # aplikace nebezi
    skip = ui_only()
    stamps = [os.path.getmtime(p) for p in glob.glob(os.path.join(ROOT, "*.py"))
              if os.path.basename(p) not in skip]
    code = max(stamps) if stamps else 0.0
    if float(stav.get("kod") or 0) >= code - 0.001:
        return 0
    try:
        if abs(float(open(MARK).read()) - code) < 0.001:
            return 0  # pro tuto verzi uz pripomenuto
    except Exception:
        pass
    try:
        with open(MARK, "w") as f:
            f.write(repr(code))
    except OSError:
        pass
    reason = ("Aplikace RGB-LCD na pozadi bezi se starsi verzi kodu, nez je ted na disku - "
              "zmeny se projevi az po restartu. Rekni to uzivateli jednou kratkou vetou cesky "
              "(v okne nastaveni vlevo dole tlacitko „Restartovat aplikaci“, nebo ukoncit.bat a "
              "spustit_na_pozadi.bat). Nic dalsiho nedelej a aplikaci sam nerestartuj.")
    sys.stdout.write(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
