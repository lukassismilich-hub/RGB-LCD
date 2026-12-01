"""Hook PostToolUse (Edit / Write): po uprave souboru .py zkontroluje syntaxi.

Chybu vrati Claudovi (exit 2 + popis na stderr), aby ji hned opravil.
Nic nezapisuje (ani __pycache__) - jen compile() ze zdrojoveho textu.
"""
import json
import sys


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except Exception:
        return 0
    path = (data.get("tool_input") or {}).get("file_path") or ""
    if not path.lower().endswith((".py", ".pyw")):
        return 0
    try:
        with open(path, "rb") as f:
            source = f.read()
    except OSError:
        return 0
    try:
        compile(source, path, "exec")
    except SyntaxError as e:
        line = (e.text or "").rstrip()
        msg = (f"Chyba syntaxe v {path}, radek {e.lineno}: {e.msg}\n"
               f"    {line}\nOprav ji, nez budes pokracovat.\n")
        sys.stderr.buffer.write(msg.encode("utf-8"))
        return 2
    except ValueError as e:  # napr. nulovy bajt ve zdroji
        sys.stderr.buffer.write(f"Soubor {path} nejde prelozit: {e}\n".encode("utf-8"))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
