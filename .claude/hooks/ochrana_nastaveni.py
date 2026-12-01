"""Hook PreToolUse (Edit / Write): uprava uzivatelova nastaveni se nejdriv zepta.

config.json = barvy, krivky chlazeni, obrazovky uzivatele; config.zaloha.json = jeho
zaloha; klavesnice_m.json = posledni M. Prikazy shellu hlida pojistka_chlazeni.py.
"""
import json
import os
import sys

PROTECTED = {"config.json", "config.zaloha.json", "klavesnice_m.json"}


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except Exception:
        return 0
    path = (data.get("tool_input") or {}).get("file_path") or ""
    if os.path.basename(path).lower() in PROTECTED:
        out = {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason":
                f"{os.path.basename(path)} je nastaveni uzivatele (barvy, krivky chlazeni, "
                "obrazovky) - zmena jen s jeho souhlasem."}}
        sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
