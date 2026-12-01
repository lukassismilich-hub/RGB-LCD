# RGB-LCD – ovládání NZXT Krakenu, chlazení a RGB bez NZXT CAM

## Kdo s projektem pracuje – čti jako první
*(This file describes the original author's own PC. If you are working with someone else, follow this section first.)*

Zbytek tohoto souboru popisuje počítač, nastavení a zvyky **autora projektu** (hardware, cesty, křivky chlazení, „uživatel“ = autor). Projekt je veřejně na GitHubu (lukassismilich-hub/RGB-LCD), takže s ním může pracovat i někdo jiný.

- **Autor** = repozitář ve složce `C:\RGB-LCD` na počítači s uživatelskou složkou `C:\Users\lukas` a git `user.email` `344968532+lukassismilich-hub@users.noreply.github.com`. Pak platí celý soubor beze změny.
- **Kdokoli jiný:**
  - Odpovídej jazykem, kterým píše uživatel (pravidlo „vždy česky“ platí jen pro autora).
  - Nepředpokládej, že má stejný hardware. Než začneš měnit kód nebo nastavení, zeptej se na jeho sestavu (Kraken, řadiče LED a ventilátory, deska, grafika, klávesnice, Alphacool) a postupuj podle `docs/UPRAVY.md` (co jde vypnout v okně, co vyžaduje úpravu kódu a kde).
  - Křivky chlazení, počty LED, rozmístění ve skříni, cesty k Pythonu a data v `config.json` jsou autorova, ne jeho. `config.json` je nastavení autora – s jiným hardwarem je lepší začít od výchozího (smazat ho, aplikace vytvoří výchozí).
  - Pravidla v sekci „Chlazení – BEZPEČNOST MÁ PŘEDNOST“ platí pro každého: žádný test, který nechá pumpu nebo ventilátory na nízkém pevném výkonu bez pojistky, a před každým testem chlazení se zeptat.
  - Protokoly LED desky a grafické karty jsou ověřené jen na autorově hardwaru – na jiném zařízení neposílej příkazy podle odhadu (hlavně ne na jiné adresy I2C grafické karty).
  - Ostatní části (struktura aplikace, vyřešené problémy, pracovní postup) platí obecně.

## Komunikace s uživatelem
- Odpovídej vždy česky. Anglické výstupy (chybové hlášky, logy, dokumentace) vždy přelož do češtiny.
- Přesnost před odhadem. Když něco nevíš, řekni to. Odhad vždy označ jako odhad.
- Příkazy pro uživatele piš konkrétně a připravené ke zkopírování (Windows, cmd/PowerShell).
- Zdrojem pravdy je kód v tomto adresáři. Tento soubor popisuje stav z předchozí práce v claude.ai – pokud se s kódem rozchází, věř kódu a upozorni na rozdíl.

## Cíl projektu
Nahradit NZXT CAM vlastní aplikací v Pythonu:
- LCD displej Krakenu s vlastními obrazovkami,
- řízení pumpy a ventilátorů,
- sjednocené ovládání RGB LED.
Uživatel preferuje softwarové řešení, žádné hardwarové úpravy.

## Hardware
- Základní deska: Gigabyte B650M Aorus Elite (ARGB hlavičky, Gigabyte RGB Fusion 2.0 5702 Controller, IT5701, FW 4.0.30.2)
- AIO: NZXT Kraken 240 RGB (RL-KR240-B1), FW 2.0.0, LCD 240×240 px, v liquidctl jako „NZXT Kraken 2023“
- NZXT 2023 RGB Controller (FW 1.5.0): kanál led1 a led2 = po jednom F140 RGB Core (8 LED, LED 1 směrem k čelu PC), led3 volný. Rychlost F140 neřídí – F140 jsou zapojené do desky na Systém 1 a Systém 2 (SYS_FAN), na CPU_FAN je tachometr pumpy (odhad podle otáček).
- Gigabyte RGB Fusion 2.0: ventilátory na desce (ne F140, každý 14 LED – 8. 11. 2026 test natočení na D_LED2: LED 15 a 16 nesvítí; dřív bylo v aplikaci nastaveno 16): na ARGB hlavičce D_LED1 jsou 2 paralelně přes rozbočovač (svítí stejně), na D_LED2 1 samostatně (od 28. 9. 2026, dřív byly všechny 3 na D_LED1). Liquidctl D_LED neovládne, když má hlavička vypnuté vestavěné efekty (přímý režim, nechal tak GCC) – řeší `led.py` vlastními příkazy podle OpenRGB (0x32 maska, 0x58/0x59 barvy po LED, pořadí GRB z kalibrace). Zóna led6 = D_LED1, led7 = D_LED2. LED desky jinak řídí Gigabyte Control Center (GCC, úloha `\GCC`) a přepisuje je – `autostart_zapnout.bat` GCC vypíná. `initialize()` občas napoprvé vrátí nesmysl (AssertionError) → opakovat.
- CPU Ryzen (teplota rychle kolísá → proto vyhlazování)
- Grafická karta Gigabyte GeForce RTX 5070 EAGLE OC SFF 12G (GV-N5070EAGLE OC-12GD), PCI 10DE:2F04, subsystém 1458:417D: boční světelný pásek = jedna zóna. Řadič LED na sběrnici I2C karty (port 1, adresa 0x75), přístup přes NvAPI (`nvapi64.dll`). Protokol z OpenRGB (`GigabyteRGBFusion2BlackwellGPUController`, karta tam je jako „RTX 5070 Eagle OC“): pakety 64 B, identifikace `10 01` → čtení 4 B `01 01 01 00` (ověřeno 7. 10. 2026), přímá barva `16 01 00 00 jas(1–10) R G B 00 zóna 00`, vestavěné režimy 0x12 (max ~9/s), uložení do paměti karty 0x13 – nepoužívá se. Test: ~370 zápisů/s bez chyby, barvu karta drží až do restartu PC. Na sběrnici jsou i jiné čipy – jiné adresy ani příkazy nezkoušet.
- Klávesnice Logitech G815 (USB 046D:C33F, drátová, podsvícení po klávesách), jinak ji řídí Logitech G HUB; aplikace ji ovládá přímo přes HID++ 2.0 – protokol, integrovaná paměť a profily → skill `klavesnice-g815`.

## Prostředí
- Windows 11, Python 3.12 v `C:\Users\lukas\AppData\Local\Programs\Python\Python312` (v PATH, funguje i `py`)
- liquidctl 1.16.0, winusbcdc 1.7, Pillow, tkinter, numpy, winrt-Windows.Media.Control (+ winrt-runtime, Foundation, Foundation.Collections, Storage.Streams) – hudba ze Spotify
- Spotify z Microsoft Store (`SpotifyAB.SpotifyMusic`, proces `Spotify.exe`)
- HWiNFO64 se zapnutým Gadget reportingem
- Aplikace: `C:\RGB-LCD\`

## Struktura aplikace
- `rgb_lcd.py` – hlavní smyčka: sběr dat, rotace obrazovek, odesílání na LCD, zápis `stav.json` (nejvýš 1× za sekundu, obsahuje i `kod` = verze kódu a `obrazovky_chyby`), log `rgb_lcd.log`. Obrazovka, kterou nejde vykreslit (`render_screen`), se jen přeskočí a zapíše do logu – chyba vykreslení nesmí sahat na chlazení ani spojení s Krakenem (dřív ji hlavní smyčka brala jako chybu komunikace).
- `kraken.py` – komunikace s Krakenem přes liquidctl (LCD, jas, stav, křivky, fixní výkon)
- `hwinfo.py` – čtení senzorů z HWiNFO; stejný název u více zařízení dostane krátké rozlišení: „Teplota disku (C:)“, „Aktuální rychlost stahování (Wi-Fi 2)“
- `systemdata.py` – hodnoty, které HWiNFO neposílá, přímo z Windows API (ctypes): `@disk C: volno/obsazeno/celkem` (GB, %), `@síť stahování/odesílání` (MB/s, součet i po adaptérech), `@síť rychlost připojení` (Mbps), `@wifi signál` (dBm), `@wifi kvalita` (%), `@wifi rychlost`
- `screens.py` – vykreslování hotových obrazovek Krakenu (Pillow), displej 240×240 → skill `kraken-lcd`
- `kraken_prvky.py` + `editor_kraken.py` – volné rozvržení obrazovky Krakenu (typ `volne`), editor, šablony → skill `kraken-lcd`
- Plastický (3D) vzhled Krakenu (`config["plasticky_vzhled"]`, `screens.PLASTIC`) → skill `kraken-lcd`
- `program_ikona.py` – ikona spuštěného programu / hry na LCD Krakenu → skill `kraken-lcd`
- `hudba.py` + `zvuk_procesu.py` + `hudba_lcd.py` – hudba ze Spotify: přehrávač, zachytávání zvuku jen Spotify, analýza, obrazovka Právě hraje, LED vizualizér → skill `hudba-spotify`
- `cooling.py` – řízení pumpy a ventilátorů podle teploty CPU, vyhlazení, pojistky. Log: skok výkonu o ≥ 10 % najednou; při zátěži (ventilátory od 40 %; konec až po 30 s pod 30 % – hystereze, jinak teplota kolem hranice zahltí log) začátek a konec zátěže a každou minutu souhrn (max. výkon a kdy, sekundy nad 90 %, max. vyhlazená i okamžitá teplota CPU)
- `ukonceni.py` – zachycení ukončení (zavření okna, Ctrl+Break, odhlášení, vypnutí PC, `WM_CLOSE` od `ukoncit.bat`), aby se stihla nahrát záloha chlazení; jediná instance (mutex `Local\RGB_LCD_dashboard`); skryté okno třídy `RGB_LCD_ukonceni`
- `camservice.py` – zastavení služby CAMService přes Windows API (při startu a když ji něco znovu spustí)
- `autostart.ps1` + `autostart_zapnout.bat` / `autostart_vypnout.bat` – naplánovaná úloha „RGB-LCD“ (při přihlášení, zpoždění 10 s, nejvyšší práva, `pythonw` bez okna) a vypnutí/zapnutí autostartu NZXT CAM (klíč StartupApproved, jako Správce úloh). Soubor .ps1 musí zůstat bez diakritiky (PS 5.1 čte bez BOM jako ANSI).
- `ukoncit.bat` – bezpečné ukončení aplikace běžící na pozadí; `spustit_na_pozadi.bat` – spustí naplánovanou úlohu
- Alphacool (`alphacool.py`, `prvky.py`, `prvky_scifi.py`, `prvky_starwars.py`, `mono.py`, `editor_alphacool.py`, `obrazky/`) – monochromatický displej 240×128 (WinUSB přes Zadig), vlastní vlákno `AlphacoolWorker`, prvky a hotové obrazovky → skill `alphacool`
- `led.py` – LED všech ventilátorů ve vlákně `LedWorker` (F140 přes NZXT, ventilátory na desce přes ARGB D_LED1 / D_LED2), při uspání a vypnutí PC zhasne → skill `led-ventilatory`
- `grafika.py` – LED grafické karty (NvAPI, I2C) → skill `led-ventilatory`
- Klávesnice G815 (`klavesnice.py`, `klavesnice_pamet.py`, `klavesy_g.py`, `klavesnice_rozlozeni.py`, `klavesnice_efekty.py`, `hlasitost.py`, `klavesy_stisk.py`, reakce na stisk, `editor_klavesnice.py`) → skill `klavesnice-g815`
- `led_efekty.py` – výpočet efektů ventilátorů bez hardwaru, efekty přidané 9. 11. a 11. 11. 2026 → skill `led-ventilatory` (styly hudby → `hudba-spotify`, klávesnice → `klavesnice-g815`)
- Analýza hudby od 11. 11. 2026 (`hudba.Analyzer`) → skill `hudba-spotify`
- Playlist efektů LED (`config["led"]["playlist"]`) a stránka LED v okně (`editor_led.py`) → skill `led-ventilatory`
- `config.py` – výchozí nastavení, načítání/ukládání, migrace starého formátu. Každé uložení nejdřív odloží předchozí platné nastavení do `config.zaloha.json` (tlačítko „Obnovit zálohu…“ v okně – obnova jde vrátit). Poškozený `config.json` se nenačte: použije se záloha (jinak výchozí nastavení) a poškozený soubor se zkopíruje do `config.poskozeny.json`. `code_stamp()` = čas poslední změny kódu, který běží na pozadí (bez souborů jen pro okno, `UI_ONLY`).
- `config.json` – uživatelské nastavení (změny se načtou za běhu podle mtime, bez restartu)
- `nastaveni.py` – okno nastavení (tkinter): postranní navigace s 5 stránkami (Kraken LCD – obrazovky, editor, živý náhled 240×240 1:1, obecné; Chlazení – dlaždice stavu, graf a body křivek; LED; Klávesnice; Alphacool), nahoře Uložit / Vrátit uložené / Obnovit zálohu a hlášení neuložených změn. Vlevo dole stav aplikace: pozná starou verzi kódu na pozadí (`kod` ve `stav.json` < `config.code_stamp()`), ukáže obrazovky, které nejde vykreslit, a tlačítko „Restartovat aplikaci“ (bezpečné ukončení jako `ukoncit.bat` + `schtasks /run` úlohy RGB-LCD jako `spustit_na_pozadi.bat`)
- `vzhled.py` – tmavý vzhled okna nastavení podle návrhu z Claude Design (https://claude.ai/artifact/VfhrwLMbyGrLZUuKCuCYpB): barvy, písma (Segoe UI, Consolas), styly ttk na základu „clam“, pomocné prvky (karta, posuvník, přepínač v řadě, barevné tlačítko, rolovací panel `ScrollFrame`)
- `stav.json` – živá data pro okno nastavení
- `fonts/` – Montserrat pro Kraken, pixelová písma pro Alphacool (velikosti, čeština, licence → skill `alphacool`)
- `spustit.bat`, `nastaveni.bat`

## Vyřešené problémy – neřeš znovu
- CAM a liquidctl kolidují. Služba `CAMService` drží rozhraní displeje i při zavřeném CAM → nutné `Stop-Service CAMService` (vyžaduje práva správce).
- winusbcdc 1.7 bez zadaného VID/PID nevrátí žádná rozhraní → volat s `vid=0x1E71, pid=0x300E`.
- Kraken 2023 se registruje pod GUID `{300e300d-7EE7-1125-0724-101503010819}`, ne pod standardním GUID, který hledá liquidctl.
- Rozhraní displeje (Interface 0, třída USBDevice) má WinUSB nativně – Zadig není potřeba.
- Obrázky na LCD se při startu některých her (Diablo IV) ztrácely – asi polovina, náhodně (test s čísly 1–15). liquidctl `_send_2023_data_fw2` po příkazu začátku přenosu (`36 01`) čte prostě další zprávu HID a ve frontě bývaly staré zprávy (`ff 01`, `75 xx` = odpovědi na čtení stavu) místo potvrzení `37 01`. `kraken.show()` proto frontu nejdřív vyprázdní (`clear_enqueued_reports`), čeká na `37 01` / `37 02` (jiné zprávy přeskočí), při `ff` nebo bez odpovědi data neposílá a zkusí to až 3× (`SEND_TRIES`); vrátí False → hlavní smyčka obrázek pošle znovu v dalším kole. Po opravě Kraken při startu Diabla neodmítl nic (pomohlo už vyprázdnění fronty); kdyby odmítl, zapíše se počet do logu (nejvýš 1× za minutu).
- Převod obrázku do formátu LCD (RGB565, 2 bajty na pixel) dělá `kraken.rgb565()` přes tabulky Pillow – bajty shodné s liquidctl `_prepare_static_file_rgb16` (ověřeno pro všechna 4 otočení), ale 0,5 ms místo ~10 ms (pythonová smyčka přes 57 600 pixelů) a bez komprese do PNG; PNG se posílá jen u prvního obrázku po připojení (`set_screen`).
- Přenos obrázku na LCD trvá 30–80 ms. Obrázek se posílá jen při změně; hodnoty se obnovují podle „Obnova hodnot“ (nejméně 0,25 s), obrazovky se střídají podle „Rotace obrazovek“.
- Grafika se kreslí ve 3× rozlišení (720×720), Lanczos downsampling, ořez na obsah a roztažení na celý displej.
- Vykreslení obrazovky stojí 17–40 ms (měřeno 8. 11. 2026), při obnově 0,25 s to bylo ~10 % jádra. Hlavní smyčka proto volá `screens.render_cached`: obrazovka se kreslí znovu jen při změně nastavení, hodnot a historie jejích senzorů (`used_sensors` + napevno čtené `EXTRA_SENSORS`, u `sit_disky` všechny `@disk …`) nebo celé sekundy u hodin a prvků závislých na čase (`TIME_TYPES`, `TIME_ITEMS`). Nový typ obrazovky, který čte senzor mimo klíče `senzor*` nebo závisí na čase, je nutné doplnit tam, jinak na LCD zamrzne. Historie grafů (`rgb_lcd.update_history`) přidá bod jen v kole, kdy HWiNFO obnovilo hodnoty (změnil se některý senzor, HWiNFO mění nejvýš 1× za s), nejvýš 1× za `HISTORY_STEP_S` (bez HWiNFO po 2 s) – dřív se každá hodnota uložila 4× a obrazovky s grafem se kreslily 4× za s; teď se každá obrazovka rotace kreslí ~1× za s (vykreslení průměrně 4,7 → 2,6 % jádra, měřeno 11. 11. 2026). Grafy rozprostírají historii přes celou šířku, počet bodů na rozsah nemá vliv.
- Držený Shift / Ctrl se při řízení klávesnice z aplikace po chvíli „pustil“ (např. označování v Excelu; nahlásil uživatel 20. 11. 2026). Diagnostika (raw input + hook + GetAsyncKeyState) ukázala, že „puštěno“ posílá sama G815 a drženou klávesu pak znovu neohlásí. Test po fázích: režim z počítače, čtení stavu 30×/s ani snímky podsvícení 30×/s nevadí, vadí příkaz softwarového ovládání G-kláves 0x8010 / kontrolek M 0x8020 / 0x8030 (který z nich, nerozlišeno) – firmware při něm vynuluje držené klávesy. Aplikace je posílala každých 5 s (`CHECK_S`); teď jen při startu, změně M a po návratu klávesnice do paměti. Ověřeno: 2× 30 s držení bez přerušení. Tyto příkazy neposílat periodicky.
- Chyba zápisu `stav.json` nesmí shodit hlavní smyčku: 11. 11. 2026 nová analýza hudby posílala do stavu numpy `float32` (`round()` u numpy vrací zase `float32`), `json.dump` selhal a smyčka to brala jako chybu Krakenu – 251× za noc záložní křivky chlazení, odpojení a připojení Krakenu, LCD stál a přibývaly popisovače (Mutant / Event, ~40 za minutu). `write_state` teď převádí numpy hodnoty (`_json_default`) a jinou chybu jen zapíše do logu; `Music.status()` dává `float`. Hodnoty z numpy do JSON / stavu vždy přes `float()`.
- numpy (OpenBLAS) si při importu zabere buffery pro každé vlákno CPU – při 16 vláknech ~490 MB soukromé paměti a 15 vláken navíc. `hudba.py` proto před importem numpy nastaví `OPENBLAS_NUM_THREADS=1` (aplikace 550 MB → 65 MB, vláken 33 → 18; analýza stejně rychlá, 0,7 % jádra).
- Zátěž po vláknech: `stav.json` má `vlakna` = {jméno vlákna: číslo vlákna ve Windows}; časy vláken spolehlivě z `NtQuerySystemInformation` (čítače výkonu „Vlákno“ dávají u vlákna `led` nesmyslné špičky). Měřeno 11. 11. 2026 bez hudby: celkem ~10–13 % jednoho jádra (hlavní smyčka 4–6 %, hlavně vykreslení LCD ~40 ms asi 1× za s; LED 4–5 %, z toho většina zápisy USB v jádře; Alphacool 1 %; klávesnice 0,4 %). Při hudbě (měřeno naživo 11. 11. 2026 po úpravě historie): celkem ~19 % jádra – LED 11 % (z toho 8 % v jádře systému: zápisy USB; vizualizér stihne jen ~25 snímků/s místo 50, výpočet snímku je ~0,5 ms, zbytek je odesílání – uživatel to zatím neřeší), hlavní smyčka 3 %, zvuk a analýza 2,4 %, Alphacool 1 %, klávesnice 0,6 %.
- Jas LCD je na 100 %, víc hardwarově nejde. Jas grafiky řeší tučnější písmo, silnější prvky a gama grafiky (výchozí 0.65).
- HWiNFO data z registru `HKCU\Software\HWiNFO64\VSB`. Názvy senzorů jsou česky: „CPU (Tctl/Tdie)“, „Teplota GPU“, „Takt jader“ (MHz), „Takt GPU“.
- Senzor, u kterého je v HWiNFO zaškrtnuté „Report value in Gadget“, se automaticky přidá jako obrazovka s obloukem.
- Interní zdroje dat z Krakenu: `@kapalina`, `@pumpa`, `@pumpa_vykon`, `@ventilatory`, `@ventilatory_vykon`.
- Posuvník „Velikost textu“ (0,7–1,4) mění text vůči barům; hodiny řídí jen „Velikost obsahu“.

## Chlazení – BEZPEČNOST MÁ PŘEDNOST
- Kraken sám umí řídit jen podle teploty kapaliny. V režimu CPU proto aplikace každou sekundu vezme teplotu CPU z HWiNFO, zprůměruje ji za 5 s a pošle výkon, pokud se změní alespoň o 2 %.
- Uživatelovy křivky (teplota CPU → výkon):
  - pumpa: 20 % do 75 °C, 45 % při 80 °C, 75 % při 85 °C, 100 % od 90 °C
  - ventilátory: 10 % do 75 °C, 30 % při 80–85 °C, 80 % při 90 °C, 100 % od 95 °C
- Pojistky: záložní křivky podle kapaliny se nahrají do Krakenu (ten se pak řídí sám), když:
  - teplota CPU z HWiNFO chybí déle než 5 s,
  - teplota CPU z HWiNFO se 20 s vůbec nezmění (HWiNFO zamrzlo; běžně se mění skoro každou sekundu, nejdelší naměřená pauza 3 s – `cooling.STALE_LIMIT_S`),
  - aplikace končí – Ctrl+C, zavření okna, Ctrl+Break (handler konzole), odhlášení a vypnutí PC (skryté okno, `WM_ENDSESSION`; handler konzole tyto události nedostane, protože Python má načtenou user32.dll),
  - nastane chyba komunikace s Krakenem (před odpojením),
  - řízení je v nastavení vypnuté.
  `Cooling.needs_fallback` je po startu True (Kraken může být na pevném výkonu po pádu předchozí instance) a maže se jen úspěšným nahráním křivek podle kapaliny.
- Bod 100 % od 59 °C kapaliny přidává do každé křivky liquidctl (`_CRITICAL_TEMPERATURE` v kraken3.py), i do „pevného“ výkonu. Pumpa minimum 20 % (kraken.py i liquidctl).
- Nezachytí se: zabití procesu (Správce úloh, `taskkill /F`), pád Pythonu, výpadek proudu. Pak Kraken zůstane na posledním výkonu až do 59 °C kapaliny.
- Nikdy nespouštěj test, který nechá pumpu nebo ventilátory na nízkém fixním výkonu bez pojistky. Před každým testem, který mění chlazení, se uživatele zeptej.

## Co zbývá
1. ~~Ovládání LED~~ – hotovo (`led.py`, záložka LED). Kraken 2023 (PID 0x300E) nemá v liquidctl 1.16 žádné LED kanály. Otevřené: rychlost F140 na SYS_FAN desky – liquidctl ji neumí (BIOS Smart Fan 6, nebo LibreHardwareMonitor + ovladač jádra).
2. ~~Automatické spuštění po startu Windows~~ – hotovo (`autostart_zapnout.bat`). Bez ikony v liště jde aplikaci ukončit jen přes `ukoncit.bat` (zabití ve Správci úloh přeskočí zálohu chlazení!).
3. **Ikona v systémové liště.**
4. Klávesnice G815: synchronizace s ventilátory („jako F140 / deska“) – 9. 11. 2026 uživatel odložil, volba je v okně skrytá a `led.kb_own` vrací vždy True (kód jedné barvy v `render` zůstal). ~~Přepínání efektů klávesami G1–G5, nastavení M1–M3 a předvolby~~ – hotovo (`klavesy_g.py`).
6. Klávesnice G815: zapsat rozložení po klávesách do paměti (efekt 0x0C) – frameEnd s uložením nefunguje (6 pokusů 9. 11. 2026); další krok záznam USB při ukládání z G HUB: `usb_zaznam_start.bat` / `usb_zaznam_stop.bat` (jako správce, logman, bez instalace), pak rozbor `usb_zaznam.etl`.
5. ~~Klávesnice G815: efekty jen na část kláves~~ – hotovo (části klávesnice, `vrstvy_klavesnice`).

## Pracovní postup
- Podrobnosti k jednotlivým částem jsou ve skills v `.claude/skills/` (načítají se podle potřeby): `kraken-lcd`, `hudba-spotify`, `led-ventilatory`, `klavesnice-g815`, `alphacool`. Před prací na části si příslušný skill načti; po změně aktualizuj jeho SKILL.md, ne tento soubor.
- Hooky v `.claude/settings.local.json` (jen u autora, mimo git; skripty v `.claude/hooks/`):
  - `kontrola_syntaxe.py` – po úpravě .py kontrola syntaxe,
  - `pojistka_chlazeni.py` – před příkazem: zabití Pythonu zakázáno; liquidctl `set` / `initialize`, ruční testy `kraken.py` / `grafika.py` / `klavesnice_pamet.py` s argumenty, zápis / mazání `config.json` a git příkazy, které zahodí neuložené změny (stash, reset --hard, checkout ., clean), se ptají,
  - `ochrana_nastaveni.py` – úprava `config.json`, `config.zaloha.json`, `klavesnice_m.json` se ptá,
  - `pripominka_restartu.py` – na konci práce, když aplikace na pozadí běží se starší verzí kódu, to Claude uživateli jednou řekne (soubor `.pripomenuto`).
- Agenti v `.claude/agents/`: `hw-bezpecnost` – před commitem změn v chlazení, LED, grafice, klávesnici nebo hlavní smyčce ho spusť (kontrola diffu proti pravidlům bezpečnosti); `cteni-logu` – když uživatel hlásí, že se něco stalo, projde `rgb_lcd.log*` a vrátí shrnutí.
- Pozor: běžící aplikace se starým kódem nový typ efektu nezná a ventilátory by zhasly – po uložení nového efektu je nutné „Restartovat aplikaci“ (okno starou verzi kódu hlásí).
- Před většími změnami udělej git commit.
- Běžící aplikace drží USB zařízení – před testy přes liquidctl ji ukonči.
- Po změnách ověř syntaxi (`py -m py_compile`) a zkontroluj `rgb_lcd.log`.
