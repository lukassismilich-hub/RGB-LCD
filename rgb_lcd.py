# rgb_lcd.py - dashboard na displej NZXT Kraken 2023
# Spusteni: py rgb_lcd.py   (ukonceni Ctrl+C nebo zavrenim okna - chlazeni prevezme
#           Kraken podle krivek kapaliny, displej se vrati na teplotu kapaliny)
#           Bez konzole: pythonw rgb_lcd.py (tak ji spousti autostart), ukonceni ukoncit.bat.
# Nastaveni: nastaveni.bat - zmeny se projevi za behu, bez restartu.

import json
import logging
import logging.handlers
import os
import sys
import threading
import time
from collections import deque

from alphacool import AlphacoolWorker
import camservice
import config
from cooling import Cooling
import hudba
import hwinfo
from led import LedWorker
import mono
import program_ikona
import screens
import systemdata
from kraken import Kraken
import ukonceni
from ukonceni import STOP, pause

BASE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(BASE, "stav.json")      # aktualni data pro okno nastaveni
STATE_EVERY_S = 1.0                          # okno nastaveni cte stav.json 1x za sekundu
# Bod historie grafu nejvys 1x za sekundu: HWiNFO meni hodnoty nejvys 1x za s, pri obnove 0,25 s
# se do grafu ukladala kazda hodnota 4x a grafy se zbytecne kreslily 4x za sekundu.
HISTORY_STEP_S = 1.0

log = logging.getLogger("rgb_lcd")


def setup_logging():
    handlers = [logging.handlers.RotatingFileHandler(
        os.path.join(BASE, "rgb_lcd.log"), maxBytes=1_000_000, backupCount=3, encoding="utf-8")]
    if sys.stdout is not None:                   # pythonw (autostart) nema konzoli
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=handlers)
    # liquidctl pise pri kazdem nastaveni vykonu 40 radku krivky - staci varovani a chyby
    logging.getLogger("liquidctl").setLevel(logging.WARNING)

    def excepthook(exc_type, exc, tb):           # bez konzole by chyba zmizela
        log.critical("Neosetrena chyba:", exc_info=(exc_type, exc, tb))
    sys.excepthook = excepthook


def hand_over(kraken, cooling, cool, reason):
    """Predat chlazeni Krakenu (krivky podle kapaliny). Kdyz neni pripojeny, zkusi se
    pripojit - jinak by mohl zustat na poslednim pevnem vykonu."""
    if not cooling.needs_fallback:
        return
    if kraken.dev is None:
        try:
            kraken.open()
        except Exception as e:
            log.error("Zalozni krivky nejde nahrat, Kraken neni pripojeny: %s", e)
            return
    cooling.shutdown(kraken, cool, reason)


def collect(kraken):
    data = hwinfo.read_full()
    data.update(systemdata.read())          # disky, sit, Wi-Fi (HWiNFO je neposila)
    data.update(kraken.status())
    return data



_last_poll = {"sig": None, "t": 0.0}


def update_history(history, cfg, data):
    """Historie hodnot pro obrazovky typu graf: {senzor: deque[(cas, hodnota)]}.
    Novy bod vsech grafu jen v kole, kdy HWiNFO obnovilo hodnoty (zmenil se nektery senzor) - tedy
    ve stejnem kole jako cisla na obrazovce, takze se obrazovka s grafem prekresli jednou, ne dvakrat.
    Nejvys 1x za HISTORY_STEP_S; kdyz HWiNFO nic neposila, po 2x HISTORY_STEP_S i tak."""
    now = time.monotonic()
    sig = hash(tuple(v.get("value") for k, v in data.items() if not k.startswith("@")))
    polled = sig != _last_poll["sig"]
    _last_poll["sig"] = sig
    age = now - _last_poll["t"]
    sample = age >= 2 * HISTORY_STEP_S or (polled and age >= 0.75 * HISTORY_STEP_S)
    if sample:
        _last_poll["t"] = now
    keep = screens.history_spans(cfg["obrazovky"])        # grafy na Krakenu
    for name, span in mono.graph_sensors(cfg.get("alphacool", {})).items():   # grafy na Alphacoolu
        keep[name] = max(keep.get(name, 0), span)
    for name in list(history):
        if name not in keep:
            del history[name]
    for name, span in keep.items():
        dq = history.setdefault(name, deque())
        item = data.get(name)
        if item is not None and (sample or not dq):
            dq.append((now, item["value"]))
        while dq and now - dq[0][0] > span:
            dq.popleft()
    return {k: [v for _, v in dq] for k, dq in history.items()}


def _json_default(o):
    """Hodnoty, ktere json.dump neumi (numpy float32 / int64 z analyzy hudby): na cislo, jinak text."""
    try:
        return o.item()
    except Exception:
        return str(o)


_state_error = [None]


def write_state(data, cooling_state, hist, alpha_state, led_state, code, problems, program, music):
    """stav.json pro okno nastaveni. Chyba zapisu se jen zapise do logu - nesmi shodit hlavni
    smycku (ta by ji brala jako chybu Krakenu a prepnula chlazeni na zalozni krivky)."""
    try:
        state = json.dumps({"cas": time.time(), "kod": code, "data": data, "chlazeni": cooling_state,
                            "historie": hist, "alphacool": alpha_state, "led": led_state,
                            "obrazovky_chyby": problems, "program": program, "hudba": music,
                            # jmeno vlakna -> cislo ve Windows (zatez po vlaknech z citacu vykonu)
                            "vlakna": {t.name: t.native_id for t in threading.enumerate()}},
                           ensure_ascii=False, default=_json_default)
        tmp = STATE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(state)
        os.replace(tmp, STATE)
        _state_error[0] = None
    except OSError:
        pass
    except Exception as e:
        if str(e) != _state_error[0]:
            _state_error[0] = str(e)
            log.error("stav.json nejde zapsat (%s) - okno nastaveni neuvidi aktualni stav.", e)


def render_program(watcher, cfg, bad):
    """(obrazek, program): ikona prave spusteneho programu (program_ikona), nebo (None, None)
    = bezne obrazovky. Dobu zobrazeni spusti hlavni smycka, az Kraken obrazek prijme."""
    cur = watcher.active()
    if cur is None:
        return None, None
    if cur["img"] is None:
        try:
            pc = program_ikona.settings(cfg.get("ikona_programu"))
            cur["img"] = program_ikona.render(cur["icon"], cur["name"], cfg.get("gama_grafiky", 0.65),
                                              cur.get("nazev", pc.get("nazev", True)),
                                              cur.get("zare", pc.get("zare", True)))   # test ma vlastni
        except Exception as e:
            if "ikona" not in bad:
                bad["ikona"] = f"ikona programu: {e}"
                log.error("Ikonu programu %s nejde vykreslit (%s).", cur.get("exe"), e)
            cur["until"] = 0
            return None, None
    return cur["img"], cur


def start_program(cur):
    """Kraken ikonu prijal - od ted bezi doba zobrazeni."""
    if cur is not None and cur["until"] is None:
        now = time.monotonic()
        cur["until"] = now + cur["secs"]
        log.info("Ikona programu na LCD: %s (%.1f s po zachyceni, na %g s).", cur["name"],
                 now - cur["found"], cur["secs"])


def render_music(music, cfg, bad):
    """(obrazek, skladba): obrazovka "Prave hraje" na zacatku skladby ze Spotify (hudba.py),
    nebo (None, None). Dobu zobrazeni spusti hlavni smycka, az Kraken obrazek prijme."""
    cur = music.lcd_active()
    if cur is None:
        return None, None
    try:
        import hudba_lcd
        img = hudba_lcd.render(cur["track"], hudba.lcd_settings(cfg.get("hudba")), music.progress(),
                               cfg.get("gama_grafiky", 0.65), cfg.get("plasticky_vzhled", True))
    except Exception as e:
        if "hudba" not in bad:
            bad["hudba"] = f"právě hraje: {e}"
            log.error("Obrazovku Právě hraje nejde vykreslit (%s).", e)
        cur["until"] = 0
        return None, None
    return img, cur


def start_music(cur):
    """Kraken obrazovku Prave hraje prijal - od ted bezi doba zobrazeni."""
    if cur is not None and cur["until"] is None:
        now = time.monotonic()
        cur["until"] = now + cur["secs"]
        tr = cur["track"]
        log.info("Právě hraje na LCD: %s – %s (%.1f s po změně skladby, na %g s).", tr.get("interpret"),
                 tr.get("nazev"), now - cur["found"], cur["secs"])


def wait(seconds, *wake):
    """pause(), ktera skonci driv, kdyz se spusti program s ikonou nebo zacne skladba (at je na LCD hned)."""
    end = time.monotonic() + seconds
    while not STOP.is_set() and not any(w.is_set() for w in wake):
        left = end - time.monotonic()
        if left <= 0:
            return
        pause(min(0.05, left))
    for w in wake:
        w.clear()


def render_screen(cfg, data, hist, seen_max, rot, bad):
    """Vykreslit aktualni obrazovku rotace. Chybna obrazovka (napr. typ, ktery tahle verze
    neumi) se preskoci a zapise do logu jen jednou - chyba vykresleni nesmi sahat na chlazeni
    ani spojeni s Krakenem. Vrati obrazek, nebo None (nejde vykreslit nic)."""
    try:
        lst = screens.build_list(cfg, data, seen_max)
    except Exception as e:
        if "seznam" not in bad:
            bad["seznam"] = f"seznam obrazovek: {e}"
            log.error("Seznam obrazovek nejde sestavit (%s).", e)
        lst = [{"typ": "hodiny"}]
    now = time.monotonic()
    if now >= rot["next"]:
        rot["idx"] = (rot["idx"] + 1) % len(lst) if rot["started"] else 0
        rot["next"] = now + float(cfg["rotace_s"])
        rot["started"] = True
    for _ in range(len(lst)):
        rot["idx"] %= len(lst)
        scr = lst[rot["idx"]]
        key = json.dumps(scr, sort_keys=True, ensure_ascii=False)
        try:
            return screens.render_cached(scr, data, cfg["velikost_obsahu"], cfg["gama_grafiky"],
                                         cfg.get("velikost_textu", 1.0), hist, cfg.get("plasticky_vzhled", True),
                                         cfg.get("plasticka_zare", False))
        except Exception as e:
            if scr.get("typ") not in screens.DRAW:
                e = "tahle verze aplikace typ nezná - restartuj aplikaci"
            if key not in bad:
                bad[key] = f"{screens.TYPES.get(scr.get('typ'), scr.get('typ'))}: {e}"
                log.error("Obrazovku %s nejde vykreslit (%s) - preskakuji ji.", scr.get("typ"), e)
            rot["idx"] += 1                      # zkusit dalsi obrazovku v rotaci
    try:                                         # nejde vykreslit nic: aspon hodiny
        return screens.render({"typ": "hodiny"}, data, 0.92, cfg.get("gama_grafiky", 0.65),
                              plastic=cfg.get("plasticky_vzhled", True), glow=cfg.get("plasticka_zare", False))
    except Exception:
        return None


def main():
    setup_logging()
    if not ukonceni.single_instance():
        log.warning("Aplikace uz bezi (nejspis z automatickeho spusteni) - druha instance konci. "
                    "Ukoncit ji jde pres ukoncit.bat.")
        return
    ukonceni.install()
    log.info("Start aplikace.")
    camservice.stop()
    cfg = config.load()
    cfg_time = config.mtime()
    kraken = Kraken(cfg["jas"])
    cooling = Cooling()
    history = {}
    seen_max = {}
    rot = {"idx": 0, "next": 0.0, "started": False}     # rotace obrazovek
    bad_screens = {}                                   # obrazovky, ktere nejde vykreslit (klic -> chyba)
    last_bytes = None
    last_state = 0.0
    slow_warned = 0.0
    rejected_logged = (0, 0.0)           # (pocet odmitnutych obrazku, cas posledniho zapisu do logu)
    code = config.code_stamp()                         # verze kodu - okno nastaveni pozna starou verzi
    warned_hwinfo = False
    alpha = AlphacoolWorker()            # vlastni vlakno - chlazeni nezdrzuje
    alpha.start()
    leds = LedWorker()                   # LED ventilatoru a desky, taky vlastni vlakno
    leds.start()
    leds.update(cfg["led"])
    ukonceni.on_power(suspend=leds.blackout, resume=leds.resume)   # spanek: LED zhasnout
    watcher = program_ikona.Watcher()    # ikona spusteneho programu na LCD, vlastni vlakno
    watcher.update(cfg.get("ikona_programu"))
    watcher.start()
    music = hudba.Music()                # Spotify: obrazovka Prave hraje a hudebni vizualizer LED
    music.update(cfg.get("hudba"), cfg["led"].get("hudba"))
    music_led = cfg["led"].get("hudba")  # nastaveni hudby LED v analyze (i z nahledu v okne - leds.music_led)
    music.start()
    leds.music = music

    try:
        while not STOP.is_set():
            loop_start = time.monotonic()
            song = None                          # obrazovka Prave hraje v tomto kole
            try:
                if kraken.dev is None:
                    kraken.open()
                    last_bytes = None
                    log.info("Kraken pripojen.")
                    cooling.reset()

                # zmena nastaveni za behu
                if config.mtime() != cfg_time:
                    cfg_time = config.mtime()
                    old_jas = cfg["jas"]
                    old_cool = cfg.get("chlazeni")
                    cfg = config.load()
                    if cfg.get("chlazeni") != old_cool:
                        cooling.reset()
                    screens.clear_cache()
                    bad_screens.clear()
                    last_bytes = None
                    if cfg["jas"] != old_jas:
                        kraken.set_brightness(cfg["jas"])
                    watcher.update(cfg.get("ikona_programu"))
                    music_led = cfg["led"].get("hudba")
                    music.update(cfg.get("hudba"), music_led)
                    log.info("Nastaveni nacteno znovu.")

                data = collect(kraken)
                cooling.update(kraken, cfg["chlazeni"], data)
                hist = update_history(history, cfg, data)
                alpha.update(cfg["alphacool"], data, hist, cfg["obnova_s"])
                leds.update(cfg["led"], data)
                if leds.music_led is not None and leds.music_led != music_led:   # nahled z okna (bez ulozeni)
                    music_led = leds.music_led
                    try:                         # chyba hudby nesmi vypadat jako chyba Krakenu (chlazeni)
                        music.update(cfg.get("hudba"), music_led)
                    except Exception as e:
                        log.warning("Hudba: nastavení z náhledu – %s", e)
                if time.monotonic() - last_state >= STATE_EVERY_S:
                    write_state(data, cooling.state, hist, alpha.state, leds.state, code,
                                sorted(bad_screens.values()), watcher.state, music.status())
                    last_state = time.monotonic()
                if not any(not k.startswith("@") for k in data) and not warned_hwinfo:
                    log.warning("Z HWiNFO nejsou data - bezi HWiNFO se zapnutym Gadget reportingem?")
                    warned_hwinfo = True
                for name, item in data.items():
                    seen_max[name] = max(seen_max.get(name, item["value"]), item["value"])

                img, prog = render_program(watcher, cfg, bad_screens)
                mimg, mcur = render_music(music, cfg, bad_screens)
                if mimg is not None:             # ikona programu i skladba: vyhraje novejsi udalost
                    if img is None or mcur["found"] >= prog["found"]:
                        if prog is not None:
                            prog["until"] = 0    # starsi ikona uz se neukaze
                        img, prog, song = mimg, None, mcur
                    else:
                        mcur["until"] = 0
                if img is None:
                    img = render_screen(cfg, data, hist, seen_max, rot, bad_screens)
                else:                            # prerusena obrazovka dostane po ikone celou dobu rotace
                    rot["next"] = time.monotonic() + float(cfg["rotace_s"])
                if img is not None:
                    b = img.tobytes()
                    if b == last_bytes:          # posilame jen zmeny
                        start_program(prog)
                        start_music(song)
                    elif kraken.show(img):       # False = Kraken obrazek odmitl, dalsi kolo znovu
                        last_bytes = b
                        start_program(prog)
                        start_music(song)
                if kraken.rejected != rejected_logged[0] and time.monotonic() - rejected_logged[1] > 60:
                    log.info("LCD: Kraken odmitl %d obrazku (zaneprazdneny, napr. pri startu hry) - "
                             "posilaji se znovu.", kraken.rejected - rejected_logged[0])
                    rejected_logged = (kraken.rejected, time.monotonic())

            except KeyboardInterrupt:
                raise
            except Exception as e:
                log.error("Chyba: %s - zkusim znovu za 5 s", e)
                if "CAMService" in str(e):       # sluzbu mohl znovu spustit NZXT CAM
                    camservice.stop()
                if kraken.dev is not None:       # nenechat Kraken na pevnem vykonu
                    cooling.shutdown(kraken, cfg["chlazeni"], "chyba komunikace - ZALOHA")
                kraken.close(back_to_liquid=False)
                pause(5)
                continue

            elapsed = time.monotonic() - loop_start
            if elapsed > 2.0 and time.monotonic() - slow_warned > 60:
                log.warning("Smycka trvala %.1f s (PC vytizene nebo pomale cteni dat).", elapsed)
                slow_warned = time.monotonic()
            period = max(config.MIN_REFRESH_S, float(cfg["obnova_s"]))
            if song is not None:                 # prstenec prubehu skladby: aspon 1x za sekundu
                period = min(period, 1.0)
            wait(max(0.05, period - elapsed), watcher.wake, music.wake)
    except KeyboardInterrupt:
        log.info("Ukoncuji (Ctrl+C).")
    finally:
        try:
            hand_over(kraken, cooling, cfg["chlazeni"], "aplikace konci - ZALOHA")
            kraken.close()
            # az po predani chlazeni - to ma prednost; pri vypnuti PC LED zhasnout
            leds.stop(0.5, off=ukonceni.SHUTDOWN.is_set())
            watcher.stop()
            music.stop()
            alpha.stop(1.5)
        finally:
            ukonceni.DONE.set()


if __name__ == "__main__":
    main()
