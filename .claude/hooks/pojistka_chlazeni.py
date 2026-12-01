"""Hook PreToolUse (Bash / PowerShell): pojistka chlazeni a hardwaru.

- Zabiti procesu Pythonu (taskkill, Stop-Process, kill) = zakazano: aplikace by
  nestihla nahrat zalozni krivky chlazeni do Krakenu. Misto toho ukoncit.bat.
- Jine nasilne ukonceni procesu (napr. podle PID) = zeptat se uzivatele.
- liquidctl s prikazem set / initialize, rucni testy kraken.py a grafika.py
  s argumenty = zeptat se uzivatele (CLAUDE.md: pred kazdym testem chlazeni
  se zeptat, na grafiku nic podle odhadu).

Vysledek se vraci jako JSON (permissionDecision deny / ask), jinak nic.
"""
import json
import re
import sys

KILL = re.compile(r"\b(taskkill|stop-process|kill|pkill|killall|spps)\b", re.I)
PYTHON = re.compile(r"python|pythonw|\bpy(\.exe)?\b|rgb_lcd|nastaveni", re.I)
LIQUIDCTL = re.compile(r"\bliquidctl\b[^\n|;&]*\b(set|initialize)\b", re.I)
HW_TEST = re.compile(r"\b(kraken|grafika|klavesnice_pamet)\.py\s+\S", re.I)


def decide(cmd):
    # cely prikaz najednou: "Get-Process pythonw | Stop-Process" je v pipe
    if KILL.search(cmd):
        if PYTHON.search(cmd):
            return ("deny",
                    "Zabiti procesu Pythonu preskoci zalohu chlazeni (Kraken by zustal "
                    "na poslednim vykonu). Aplikaci ukoncuj pres ukoncit.bat, "
                    "restart pres spustit_na_pozadi.bat.")
        return ("ask",
                "Ukonceni procesu - kdyby slo o aplikaci RGB-LCD, "
                "nestihne nahrat zalohu chlazeni.")
    for part in re.split(r"[;\n|&]+", cmd):
        if LIQUIDCTL.search(part):
            return ("ask", "Prikaz liquidctl meni nastaveni Krakenu / LED - "
                           "pred testem chlazeni je nutne souhlas uzivatele.")
        if HW_TEST.search(part):
            return ("ask", "Rucni test hardwaru (Kraken / grafika / pamet klavesnice) - "
                           "potvrdi uzivatel.")
    return None


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except Exception:
        return 0
    cmd = (data.get("tool_input") or {}).get("command") or ""
    res = decide(cmd)
    if res:
        out = {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": res[0],
            "permissionDecisionReason": res[1]}}
        sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
