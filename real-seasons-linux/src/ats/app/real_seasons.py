#!/usr/bin/env python3
import os, re, json, time, shutil, subprocess, zipfile, datetime
from pathlib import Path
os.environ.setdefault("GTK_USE_PORTAL", "1")   # systemowe okno wyboru plików
import gi
import sys; sys.path.insert(0, str(Path(__file__).resolve().parent))
import savefile
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, Gio, GLib, GdkPixbuf

HERE = Path(__file__).resolve().parent
HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or HOME/".config")/"real-seasons-ats"
DATA = Path(os.environ.get("XDG_DATA_HOME") or HOME/".local/share")/"real-seasons-ats"
CONFIG.mkdir(parents=True, exist_ok=True)
CFG = CONFIG / "settings.json"
if not CFG.exists() and (CONFIG/"ustawienia.json").exists():
    (CONFIG/"ustawienia.json").rename(CFG)
KEYS = ["wiosna", "lato", "jesien", "zima"]
FIELDS = ["name","lang","exe","mod","browse","mode","days","season","lutris","play","date","every","manual","ready","todo","running","tipexe","docs","winter"]
T = {}
for line in (HERE/"lang.txt").read_text(encoding="utf-8").splitlines():
    code, *values = line.split(";")
    t = dict(zip(FIELDS, values))
    t["modes"] = [t["date"], t["every"], t["manual"]]
    t["ready"] += ": "; t["todo"] += ": "
    t.update(nolutris=t["lutris"], err="⚠ ")
    T[code] = t

for line in (HERE/"help.txt").read_text(encoding="utf-8").splitlines():
    code, *values = line.split("|")
    T[code].update(zip(["saves", "tipsaves", "tipmode", "diag", "tipdiag", "nosave"], values))

for line in (HERE/"adv.txt").read_text(encoding="utf-8").splitlines():
    code, text = line.split("|")
    T[code]["advanced"] = text

for line in (HERE/"modes.txt").read_text(encoding="utf-8").splitlines():
    code, m0, m1, m2, m3, days, terms, agree, accept, leave = line.split("|")
    T[code].update(modes=[m0, m1, m2, m3], days=days, terms=terms, agree=agree, accept=accept, leave=leave,
                   tipmode="\n".join((m0, m1, m2, m3)))

TERMS_VERSION = 1

ERRORS = []

def system_language():
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        code = os.environ.get(var, "").split(":")[0].split(".")[0].split("_")[0].lower()
        if code in ("no", "nn"): code = "nb"
        if code in T: return code
    return "en"

ENGLISH = {"01": "Frosty Winter", "02": "Spring", "03": "New Summer", "004": "Early Autumn", "005": "Late Autumn"}
SEASONS = {r.split("|")[0]: r.split("|")[1:] for r in (HERE/"seasons.txt").read_text(encoding="utf-8").splitlines()}

def display(filename):
    """Przetłumaczona nazwa pory roku; inne nazwy zostają bez zmian."""
    name, known = title(filename), list(ENGLISH.values())
    return SEASONS[current_lang()][known.index(name)] if name in known else name

HEADER = {r.split("|")[0]: r.split("|")[1:] for r in (HERE/"header.txt").read_text(encoding="utf-8").splitlines()}

def current_lang():
    return cfg["language"] if cfg["language"] in T else system_language()

cfg = dict(lang="pl", exe="", mod="", mode=0, days=7, file="", accepted=0, modes4=False, main={}, cloud=[], saves="", managed=[], language="auto", gamebase=-1,
           start=datetime.date.today().isoformat(), lutris="")
native_mod = HOME/".local/share/American Truck Simulator/mod"
if native_mod.is_dir(): cfg["mod"] = str(native_mod)
try: cfg.update(json.loads(CFG.read_text(encoding="utf-8")))
except (OSError, ValueError): pass

def system_env():
    # programy systemowe dostają środowisko bez bibliotek z AppImage
    env = dict(os.environ)
    for name in ("GI_TYPELIB_PATH", "GDK_PIXBUF_MODULE_FILE", "GSETTINGS_SCHEMA_DIR", "XDG_DATA_DIRS",
                 "GTK_PATH", "GTK_DATA_PREFIX", "GTK_EXE_PREFIX", "FONTCONFIG_FILE", "GIO_MODULE_DIR",
                 "PYTHONHOME", "GTK_USE_PORTAL", "XKB_CONFIG_ROOT", "XLOCALEDIR", "PATH"):
        old = env.pop("ORIG_" + name, None)
        if old: env[name] = old
        elif name != "PATH": env.pop(name, None)
    return env

def lutris_games():
    """Zwraca (polecenie Lutrisa, lista zainstalowanych gier)."""
    env = system_env()
    for cmd in (["lutris"], ["flatpak", "run", "net.lutris.Lutris"]):
        if not shutil.which(cmd[0], path=env.get("PATH")): continue
        try:
            out = subprocess.run(cmd + ["--list-games", "--json"], capture_output=True, text=True,
                                 timeout=30, env=env).stdout
            games = json.JSONDecoder().raw_decode(out[out.index("["):])[0]
            return cmd, games
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return None, []

def run_out(cmd):
    try: return subprocess.run(cmd, capture_output=True, text=True, timeout=30, env=system_env()).stdout
    except (OSError, subprocess.TimeoutExpired): return ""

def parse_json(text):
    for i, c in enumerate(text):
        if c in "[{":
            try: return json.JSONDecoder().raw_decode(text[i:])[0]
            except ValueError: pass
    return None

def found(name):
    return shutil.which(name, path=system_env().get("PATH"))

def flatpak_has(app):
    return bool(found("flatpak")) and subprocess.run(["flatpak", "info", app], capture_output=True, env=system_env()).returncode == 0

def bottles_entries():
    app = "com.usebottles.bottles"
    if found("bottles-cli"): cli = ["bottles-cli"]
    elif flatpak_has(app): cli = ["flatpak", "run", "--command=bottles-cli", app]
    else: return []
    result = []
    for bottle in parse_json(run_out(cli + ["--json", "list", "bottles"])) or []:
        programs = parse_json(run_out(cli + ["--json", "programs", "-b", bottle])) or []
        if isinstance(programs, dict): programs = list(programs.values())
        for p in programs:
            name = p.get("name") if isinstance(p, dict) else str(p)
            if name: result.append((f"bottles:{bottle}:{name}", f"Bottles: {name} ({bottle})",
                                    cli + ["run", "-b", bottle, "-p", name]))
    return result

def heroic_entries():
    app = "com.heroicgameslauncher.hgl"
    places = []
    if found("heroic"): places.append((["heroic"], HOME/".config/heroic"))
    if flatpak_has(app): places.append((["flatpak", "run", app], HOME/f".var/app/{app}/config/heroic"))
    result = []
    for cmd, config in places:
        try: games = json.loads((config/"sideload_apps/library.json").read_text(encoding="utf-8"))["games"]
        except (OSError, ValueError, KeyError): continue
        for g in games:
            url = f"heroic://launch?appName={g['app_name']}&runner=sideload"
            result.append((f"heroic:{g['app_name']}", f"Heroic: {g.get('title', g['app_name'])}", cmd + ["--no-gui", url]))
    return result

def steam_entries():
    app = "com.valvesoftware.Steam"
    commands = []
    if found("steam"): commands.append(("steam", "Steam", ["steam"]))
    if flatpak_has(app): commands.append(("steam-flatpak", "Steam (Flatpak)", ["flatpak", "run", app]))
    return [(key, f"{name}: American Truck Simulator", cmd + ["-applaunch", "270880"]) for key, name, cmd in commands]

def launchers():
    cmd, games = lutris_games()
    result = [(f"lutris:{g['id']}", f"Lutris: {g['name']}", cmd + [f"lutris:rungameid/{g['id']}"]) for g in games]
    for source in (steam_entries, bottles_entries, heroic_entries):
        try: result += source()
        except Exception as e: print("Real Seasons:", e)
    return result

def install_shortcut():
    # skrót z ikoną na pulpicie i w menu (sam plik AppImage nie zawsze pokazuje ikonę)
    appimage = os.environ.get("APPIMAGE")
    if not appimage: return
    try:
        icon = HOME/".local/share/icons/real-seasons-ats.png"
        icon.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE/"icon.png", icon)
        text = ("[Desktop Entry]\nType=Application\nName=Real Seasons – ATS\n"
                f'Exec="{appimage}"\nIcon={icon}\nCategories=Game;\nTerminal=false\n')
        desktop = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP)
        folders = [HOME/".local/share/applications"] + ([Path(desktop)] if desktop else [])
        for folder in folders:
            folder.mkdir(parents=True, exist_ok=True)
            f = folder/"real-seasons-ats.desktop"
            f.write_text(text, encoding="utf-8"); f.chmod(0o755)
            run_out(["gio", "set", str(f), "metadata::trusted", "true"])
        run_out(["gio", "set", appimage, "metadata::custom-icon", icon.as_uri()])
    except OSError as e:
        print("Real Seasons:", e)

def documents_dir():
    return Path(cfg["mod"]).parent   # Documents/American Truck Simulator

def save_files():
    """Pliki game.sii z profili: lokalnych i z folderów chmury Steam."""
    if cfg["saves"]:   # folder wskazany przez gracza
        root = Path(cfg["saves"])
        return [f for depth in range(5) for f in root.glob("*/" * depth + "game.sii")]
    if not cfg["mod"]: return []
    docs = documents_dir()
    roots = [docs/"profiles", docs/"steam_profiles"]
    bases = [HOME/".local/share/Steam", HOME/".steam/steam", HOME/".var/app/com.valvesoftware.Steam/.local/share/Steam"]
    for start in (docs, Path(cfg["exe"])):
        if "drive_c" in start.parts:
            drive = Path(*start.parts[:start.parts.index("drive_c") + 1])
            bases.append(drive/"Program Files (x86)/Steam")
            for pattern in ("users/*/AppData/Roaming/*/270880/remote/profiles",
                            "users/Public/Documents/*/*/270880/remote/profiles"):
                roots += drive.glob(pattern)
    for base in bases: roots += base.glob("userdata/*/270880/remote/profiles")
    roots += [Path(r) for r in cfg["cloud"]]
    return [f for root in roots for f in root.glob("*/save/*/game.sii")]

GAME_TIME = {}

def save_day(f):
    """Dzień gry z jednego zapisu albo None."""
    key = (str(f), f.stat().st_mtime)
    if key not in GAME_TIME:
        try:
            minutes = savefile.game_minutes(f.read_bytes())
            GAME_TIME[key] = None if minutes is None else minutes // 1440
        except Exception as e:
            ERRORS.append(f"{f.parent.name}: {e!r}"); GAME_TIME[key] = None
    return GAME_TIME[key]

def game_days():
    """Dzień gry z najnowszego czytelnego zapisu (0, gdy brak)."""
    try:
        for f in sorted(save_files(), key=lambda f: f.stat().st_mtime, reverse=True)[:5]:
            day = save_day(f)
            if day is not None: return day
    except OSError as e:
        print("Real Seasons:", e)
    return 0

def scan(seconds=20):
    """Szuka gry, folderu modów i zapisów z chmury Steam."""
    end = time.monotonic() + seconds
    exes, mods, cloud = [], [], []
    skip = {".cache", "node_modules", "shadercache", ".git", "Trash", "windows", "dosdevices"}
    stack = [(str(r), 0) for r in (Path("/run/media"), Path("/media"), Path("/mnt"), HOME)]   # HOME najpierw
    while stack and time.monotonic() < end:
        folder, depth = stack.pop()
        try: entries = list(os.scandir(folder))
        except OSError: continue
        here = Path(folder)
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False):
                    if e.name == "mod" and here.name == "American Truck Simulator" and any((here/x).exists() for x in ("config.cfg", "profiles", "steam_profiles")):
                        mods.append(e.path)
                    if e.name == "profiles" and here.name == "remote" and here.parent.name == "270880":
                        cloud.append(e.path)
                    if e.name not in skip and depth < 11: stack.append((e.path, depth + 1))
                elif (e.name, here.name) in (("amtrucks.exe", "win_x64"), ("amtrucks", "linux_x64")):
                    exes.append(e.path)
            except OSError: pass
    return sorted(exes), sorted(mods), sorted(cloud)

def diagnostic_report():
    """Tekst do wysłania autorowi, gdy coś nie działa."""
    def attempt(label, fn):
        try: lines.append(f"{label}: {fn()}")
        except Exception as e: lines.append(f"{label}: ERROR {e!r}")
    lines = [f"Real Seasons diagnostic {datetime.datetime.now():%Y-%m-%d %H:%M}"]
    attempt("system", lambda: next(l for l in Path("/etc/os-release").read_text().splitlines() if l.startswith("PRETTY_NAME")))
    attempt("desktop", lambda: (os.environ.get("XDG_CURRENT_DESKTOP"), os.environ.get("XDG_SESSION_TYPE")))
    attempt("settings", lambda: json.dumps(cfg, ensure_ascii=False))
    for key in ("exe", "mod", "saves"):
        attempt(key + " exists", lambda: os.path.exists(cfg[key]) if cfg[key] else "not set")
    attempt("seasons folder", lambda: season_dir())
    attempt("season files", lambda: {n: [f.name for f in main_files(n)] for n in season_files()})
    attempt("extras", lambda: [str(f.relative_to(season_dir())) for f in season_dir().glob("*/addons-fix/*.scs")])
    attempt("mod folder", lambda: [f.name for f in Path(cfg["mod"]).glob("*.scs")] if cfg["mod"] else [])
    attempt("save format", lambda: re.findall(r'uset g_save_format "\d+"', (documents_dir()/"config.cfg").read_text(errors="replace")))
    attempt("saves (newest 10)", lambda: [(str(f), f.read_bytes()[:4].decode("latin1"), "day", save_day(f))
            for f in sorted(save_files(), key=lambda f: f.stat().st_mtime, reverse=True)[:10]])
    attempt("game day", game_days)
    attempt("launchers", lambda: [name for _, name, _ in launchers()])
    lines += ["errors:"] + ERRORS
    return "\n".join(lines).replace(str(HOME), "~") + "\n"

def remove_plugin():
    """Usuwa dawną wtyczkę, która wywalała grę."""
    if not cfg["exe"]: return
    for name in ("realseasons_time.dll", "realseasons_time.so"):
        (Path(cfg["exe"]).parent/"plugins"/name).unlink(missing_ok=True)

def base_season_dir():
    """Folder seasons obok pliku AppImage (skrót na pulpicie wskazuje ten sam plik)."""
    app = os.environ.get("APPIMAGE")
    folder = (Path(app).parent if app else HERE)/"seasons-ats"
    try:
        folder.mkdir(exist_ok=True)
        numbered = lambda d: [f for f in d.glob("*.scs") if parse_name(f.name)]
        if os.path.isfile(cfg["exe"]) and not numbered(folder):
            # jednorazowo przenieś pliki z miejsca używanego przez starszą wersję
            for name in ("seasons-ats", "sezony"):
                old = Path(cfg["exe"]).parent/name
                if old.is_dir() and old.resolve() != folder.resolve():
                    for f in numbered(old): shutil.move(str(f), str(folder/f.name))
                    if numbered(folder): break
    except OSError as e:
        print("Real Seasons:", e)
    return folder

def season_dir():
    folder = base_season_dir()
    try:
        mod = Path(cfg["mod"])
        if not cfg["mod"] and folder.parent.name.lower() == "mod":
            mod = folder.parent   # pierwsze uruchomienie: AppImage leży w folderze mod
        if str(mod) != "." and folder.parent.resolve() == mod.resolve():
            inside, folder = folder, mod.parent/"seasons-ats"
            folder.mkdir(exist_ok=True)
            for f in inside.iterdir():
                if not (folder/f.name).exists(): shutil.move(str(f), str(folder/f.name))
            if not any(inside.iterdir()): inside.rmdir()
        for f in list(folder.glob("*.scs")):
            m = re.fullmatch(r"(01|02|03|004|005)(?:[ _.-]+(.*))?\.scs", f.name)
            polish = ("", None, "zima", "wiosna", "lato", "wczesna jesień", "późna jesień", "jesień")
            if m and (m.group(2) is None or m.group(2).lower() in polish):
                new = folder/f"{m.group(1)} {ENGLISH[m.group(1)]}.scs"
                if not new.exists():
                    f.rename(new)
                    if cfg["file"] == f.name: cfg["file"] = new.name
        migrate_layout(folder)
    except OSError as e:
        print("Real Seasons:", e)
    return folder

def parse_name(filename):
    """'004 Wczesna jesień.scs' -> ('004', 'Wczesna jesień'); None, gdy bez numeru."""
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)(?:[ _.-]+(.*?))?\.scs", filename)
    return (m.group(1), (m.group(2) or "").replace("_", " ").strip()) if m else None

def title(filename):
    number, name = parse_name(filename)
    return name or filename

# identyfikator pory = nazwa folderu + ".scs", np. "01 Frosty Winter.scs"
def season_folder(season_id):
    return season_dir()/season_id[:-4]

def main_files(season_id):
    return sorted((f for f in season_folder(season_id).glob("*.scs") if f.is_file()), key=lambda f: f.name.lower())

def main_file(season_id):
    """Plik główny pory roku; przy kilku ten, który wybrał gracz (albo None)."""
    files = main_files(season_id)
    if len(files) == 1: return files[0]
    chosen = cfg["main"].get(season_id[:-4])
    return next((f for f in files if f.name == chosen), None)

def season_files():
    """Pory roku mające plik .scs, w kolejności numerów."""
    base = season_dir()
    try: names = [d.name + ".scs" for d in base.iterdir() if d.is_dir() and parse_name(d.name + ".scs") and any(d.glob("*.scs"))]
    except OSError: return []
    return sorted(names, key=lambda n: (float(parse_name(n)[0]), n))

def weight(name):
    return 0.5 if name.startswith("00") else 1.0

def at_position(files, pos):
    total = 0.0
    for name in files:
        total += weight(name)
        if pos < total: return name
    return files[-1]

if not cfg["modes4"]:   # dawne numery trybów: 1 = czas gry, 2 = ręcznie
    cfg["mode"] = {1: 2, 2: 3, 3: 2}.get(cfg["mode"], cfg["mode"]); cfg["modes4"] = True

def date_file(files):
    """Kalendarz: 1 zima od 1.12, 2 wiosna od 1.03, 3 lato od 1.06, 4 wczesna jesień od 1.09, 5 późna od 16.10."""
    today = datetime.date.today()
    first = datetime.date(today.year if today.month == 12 else today.year - 1, 12, 1)
    position = (today - first).days
    marks = {1: 0, 2: 90, 3: 182, 4: 274, 5: 319}

    def begin(name):
        n = float(parse_name(name)[0]); low = int(n)
        if low >= 5: return 319 + (46 * (1 - 1 / (n - 4)) if n > 5 else 0)
        a, b = marks.get(low, 0), marks.get(low + 1, 365)
        return a if n == low else a + (b - a) * (0.5 + (n - low) / 2)

    started = [f for f in files if begin(f) <= position]
    return max(started, key=begin) if started else (files[-1] if files else None)

def remove_physics():
    """Usuwa pliki dawnego moda zimowej fizyki utworzone przez program."""
    files = [Path(cfg["mod"])/"Real Seasons - Winter Physics.scs"] if cfg["mod"] else []
    files += [season_dir()/"winter_physics.scs", season_dir()/"winter_physics.scs.bak"]
    for f in files:
        if f.is_file(): f.unlink()

def addon_dir(season_id):
    return season_folder(season_id)/"addons-fix"

def make_addon_folders():
    """Tworzy foldery pór roku z podfolderami addons-fix."""
    base = season_dir()
    folders = [f"{number} {name}" for number, name in ENGLISH.items()]
    folders += [d.name for d in base.iterdir() if d.is_dir() and parse_name(d.name + ".scs")]
    for name in folders: (base/name/"addons-fix").mkdir(parents=True, exist_ok=True)

def migrate_layout(base):
    """Układ z poprzedniej wersji (pliki w seasons, osobne foldery dodatków) -> foldery pór roku."""
    for f in list(base.glob("*.scs")):
        if f.is_file() and parse_name(f.name):
            (base/f.name[:-4]).mkdir(exist_ok=True)
            if not (base/f.name[:-4]/f.name).exists(): f.rename(base/f.name[:-4]/f.name)
    numbers = {name: number for number, name in ENGLISH.items()}
    for old in list(base.glob("* addons-fix")):
        name = old.name[:-len(" addons-fix")]
        known = [d for d in base.iterdir() if d.is_dir() and parse_name(d.name + ".scs") and parse_name(d.name + ".scs")[1] == name]
        target = (known[0] if known else base/(f"{numbers[name]} {name}" if name in numbers else name))/"addons-fix"
        target.mkdir(parents=True, exist_ok=True)
        for f in old.iterdir():
            if not (target/f.name).exists(): f.rename(target/f.name)
        if not any(old.iterdir()): old.rmdir()

def empty_mod(path, label):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("manifest.sii", 'SiiNunit\n{\nmod_package : .package_name\n{\n package_version: "1.0"\n'
                   f' display_name: "{label}"\n author: "Real Seasons"\n}}\n}}\n')

def sync_addons(current):
    """Stałe pliki RS Extra NN: dodatki bieżącej pory roku, reszta miejsc pusta."""
    mod = Path(cfg["mod"])
    per_season = {f: sorted(addon_dir(f).glob("*.scs"), key=lambda p: p.name.lower()) for f in season_files()}
    managed = set(cfg["managed"])
    old_slots = sum(1 for n in managed if re.fullmatch(r"RS Extra [0-9]+\.scs", n))
    count = max([old_slots] + [len(v) for v in per_season.values()])
    slots = [f"RS Extra {i:02d}.scs" for i in range(1, count + 1)]
    for name in slots:   # nie nadpisuj własnych modów gracza
        if name not in managed and (mod/name).exists():
            raise ValueError("mod/" + name + " !")
    for name in managed - set(slots):   # pliki z poprzedniej wersji programu
        (mod/name).unlink(missing_ok=True)
    cfg["managed"] = slots
    CFG.write_text(json.dumps(cfg), encoding="utf-8")
    extras = per_season.get(current, [])
    for i, name in enumerate(slots):
        if i < len(extras): shutil.copyfile(extras[i], mod/name)
        else: empty_mod(mod/name, name[:-4] + " (-)")

def season():
    """Nazwa pliku, który ma być teraz wczytany, albo None."""
    files = season_files()
    if not files: return None
    m, days, chosen = cfg["mode"], cfg["days"], cfg["file"]
    if m == 0: return date_file(files)
    if chosen not in files: return None
    if m == 3: return chosen
    if m == 1:   # prawdziwe dni na komputerze
        elapsed = max(0, (datetime.date.today() - datetime.date.fromisoformat(cfg["start"])).days)
        total = sum(map(weight, files))
        offset = sum(map(weight, files[:files.index(chosen)]))
        return at_position(files, (offset + elapsed / days) % total)
    day = game_days()
    if cfg["gamebase"] < 0 and day > 0: cfg["gamebase"] = day   # start odliczania
    elapsed = max(0, day - cfg["gamebase"]) if cfg["gamebase"] >= 0 else 0
    total = sum(map(weight, files))
    offset = sum(map(weight, files[:files.index(chosen)]))
    return at_position(files, (offset + elapsed / days) % total)

class App(Gtk.Window):
    def __init__(self):
        super().__init__(title="Real Seasons – ATS", border_width=8, resizable=False)
        self.set_icon_from_file(str(HERE/"icon.png"))
        self.busy = True
        g = Gtk.Grid(row_spacing=5, column_spacing=12, margin=2)
        # przewijanie na małych ekranach; na większych okno rośnie do rozmiaru treści
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_propagate_natural_width(True); self.scroll.set_propagate_natural_height(True)
        self.scroll.add(g); self.add(self.scroll)
        load = lambda n: GdkPixbuf.Pixbuf.new_from_file_at_size(str(HERE/"icon.png"), n, n)
        self.logo_small, self.logo_big = load(72), load(150)
        self.header = Gtk.Box(spacing=14); g.attach(self.header, 0, 0, 3, 1)
        self.logo = Gtk.Image.new_from_pixbuf(self.logo_small); self.header.pack_start(self.logo, False, False, 12)
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2); self.header.pack_start(head, True, True, 0)
        def link(url):
            b = Gtk.Button(label=" "); b.set_relief(Gtk.ReliefStyle.NONE); b.set_halign(Gtk.Align.CENTER)
            b.set_name("link"); b.set_tooltip_text(url)
            b.connect("clicked", lambda *_: subprocess.Popen(["xdg-open", url], env=system_env()))
            head.pack_start(b, False, False, 0); return b
        self.author = link("https://fairmods.blogspot.com")
        self.grimes = link("https://grimesmods.wordpress.com/")
        self.github = link("https://github.com/adkomtel-web?tab=repositories")
        self.github.set_label("GitHub: adkomtel-web")
        notice = Gtk.Label(label="© 2026 Real Seasons. All rights reserved.\nCopying, modifying, redistributing or sharing this software "
                           "and its files on other websites without the author's permission is strictly prohibited.")
        notice.set_line_wrap(True); notice.set_max_width_chars(48); notice.set_justify(Gtk.Justification.CENTER)
        notice.set_name("notice"); head.pack_start(notice, False, False, 4)
        self.labels = {}
        def label(key, row):
            l = Gtk.Label(xalign=0); l.set_margin_end(48); l.set_line_wrap(True); l.set_max_width_chars(22); self.labels[key] = l; g.attach(l, 0, row, 1, 1)
        label("lang", 1)
        self.lang = Gtk.ComboBoxText(); self.lang.append("auto", "Auto – " + T[system_language()]["name"])
        for code, values in T.items(): self.lang.append(code, values["name"])
        self.lang.set_active_id(cfg["language"] if cfg["language"] in T else "auto"); g.attach(self.lang, 1, 1, 2, 1)
        self.entries, self.browse, self.tips = {}, [], {}
        for row, key in enumerate(("exe", "mod", "saves"), 2):
            label(key, row)
            self.hint(g, key, row)
            e = Gtk.Entry(text=cfg[key], width_chars=30, hexpand=True); b = Gtk.Button()
            e.connect("changed", self.changed); b.connect("clicked", self.pick, key)
            self.entries[key] = e; self.browse.append(b)
            g.attach(e, 1, row, 1, 1); g.attach(b, 2, row, 1, 1)
        label("mode", 5); label("days", 6); label("season", 7)
        self.mode, self.season = Gtk.ComboBoxText(), Gtk.ComboBoxText()
        self.days = Gtk.SpinButton.new_with_range(1, 365, 1); self.days.set_value(cfg["days"])
        g.attach(self.mode, 1, 5, 2, 1); g.attach(self.days, 1, 6, 1, 1); g.attach(self.season, 1, 7, 2, 1)
        label("lutris", 8)
        self.commands = {}
        self.games = Gtk.ComboBoxText(); g.attach(self.games, 1, 8, 2, 1)
        match = ""
        for key, name, cmd in launchers():
            self.commands[key] = cmd; self.games.append(key, name)
            if not match and "american truck" in name.lower(): match = key
        saved = cfg["lutris"]
        if saved.isdigit(): saved = "lutris:" + saved
        self.games.set_active_id(saved if saved in self.commands else match)
        self.games.connect("changed", self.changed)
        self.hint(g, "mode", 5); self.hint(g, "diag", 11)
        self.diag = Gtk.Button(); g.attach(self.diag, 1, 11, 2, 1)
        self.diag.connect("clicked", lambda *_: self.safe(self.diagnose))
        self.grid = g
        self.advanced = Gtk.ToggleButton(); self.advanced.set_name("adv"); g.attach(self.advanced, 0, 12, 3, 1)
        self.advanced.set_relief(Gtk.ReliefStyle.NONE)
        self.advanced.connect("toggled", lambda b: self.show_advanced(b.get_active()))
        self.info = Gtk.Label(xalign=0); self.info.set_name("info"); self.info.set_line_wrap(True); self.info.set_max_width_chars(55); self.info.set_size_request(-1, 40); g.attach(self.info, 0, 9, 3, 1)
        self.play = Gtk.Button(); self.play.set_name("play")
        g.attach(self.play, 0, 10, 3, 1)
        self.play.connect("clicked", lambda *_: self.safe(self.start_game))
        self.lang.connect("changed", self.translate)
        self.lang.connect("changed", lambda *_: (self.fix_size(), self.show_advanced(self.advanced.get_active())))
        for w in (self.mode, self.season): w.connect("changed", self.changed, True)
        self.days.connect("value-changed", self.changed, True)
        self.connect("focus-in-event", lambda *_: self.changed())
        self.play.set_hexpand(True)
        self.translate()

    def hint(self, grid, key, row):
        tip = Gtk.Button(label="ⓘ"); tip.set_relief(Gtk.ReliefStyle.NONE); tip.set_halign(Gtk.Align.END)
        tip.connect("clicked", lambda b: self.message(b.get_tooltip_text()))
        self.tips[key] = tip; grid.attach(tip, 0, row, 1, 1)

    def look(self, advanced):
        """Widok prosty: duży tekst rozłożony na całym oknie. Zaawansowany: zwarty."""
        context = self.get_style_context()
        context.remove_class("simple") if advanced else context.add_class("simple")
        self.header.set_orientation(Gtk.Orientation.HORIZONTAL if advanced else Gtk.Orientation.VERTICAL)
        self.github.set_visible(advanced)
        self.logo.set_from_pixbuf(self.logo_small if advanced else self.logo_big)
        self.info.set_vexpand(not advanced)
        self.info.set_halign(Gtk.Align.START if advanced else Gtk.Align.CENTER)
        self.info.set_xalign(0 if advanced else 0.5)
        self.info.set_justify(Gtk.Justification.LEFT if advanced else Gtk.Justification.CENTER)

    def show_advanced(self, visible):
        self.look(visible)
        for child in self.grid.get_children():
            if self.grid.child_get_property(child, "top-attach") in (1, 2, 3, 4, 5, 6, 7, 8, 11):
                child.set_visible(visible)

    def fix_size(self):
        """Jeden rozmiar dla obu widoków: taki, jaki zajmują wszystkie ustawienia."""
        self.scroll.set_propagate_natural_width(False); self.scroll.set_propagate_natural_height(False)
        self.scroll.show_all()
        self.look(True)
        size = self.grid.get_preferred_size()[1]
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        area = monitor.get_workarea()
        width, height = min(size.width + 64, area.width - 60), min(size.height + 24, area.height - 90)
        self.scroll.set_size_request(width, height)

    def choose(self, key, found):
        d = Gtk.Dialog(title=T[current_lang()][key], transient_for=self, modal=True)
        d.add_button("OK", Gtk.ResponseType.OK)
        combo = Gtk.ComboBoxText()
        for path in found: combo.append(path, path)
        combo.set_active(0); d.get_content_area().add(combo); d.show_all()
        if d.run() == Gtk.ResponseType.OK: self.entries[key].set_text(combo.get_active_id())
        d.destroy()

    def autodetect(self):
        need_exe, need_mod = not os.path.isfile(cfg["exe"]), not os.path.isdir(cfg["mod"])
        if need_exe or need_mod or (cfg["mode"] == 2 and not game_days()):
            self.info.set_text("…")
            while Gtk.events_pending(): Gtk.main_iteration()
            exes, mods, cfg["cloud"] = scan()
            if need_exe and len(exes) == 1: self.entries["exe"].set_text(exes[0])
            elif need_exe and exes: self.choose("exe", exes)
            if need_mod:
                # preferuj folder z tego samego prefiksu Wine co gra
                prefix = cfg["exe"].split("/drive_c/")[0]
                same = [m for m in mods if m.startswith(prefix + "/drive_c/")] if "/drive_c/" in cfg["exe"] else []
                mods = same or mods
                if len(mods) == 1: self.entries["mod"].set_text(mods[0])
                elif mods: self.choose("mod", mods)
        self.changed()
        if not (os.path.isfile(cfg["exe"]) and os.path.isdir(cfg["mod"])): self.advanced.set_active(True)
        return False

    def diagnose(self, *_):
        desktop = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP)
        target = Path(desktop or HOME)/"RealSeasons-ATS-diagnostic.txt"
        target.write_text(diagnostic_report(), encoding="utf-8")
        self.message(str(target))

    def translate(self, *_):
        self.busy = True
        cfg["language"] = self.lang.get_active_id(); t = T[current_lang()]
        for k, l in self.labels.items(): l.set_text(t[k])
        self.tips["exe"].set_tooltip_text("American Truck Simulator/bin/win_x64/amtrucks.exe\n" + t["tipexe"])
        self.tips["mod"].set_tooltip_text(t["docs"] + "/American Truck Simulator/mod")
        self.listed = None
        for key in ("saves", "mode", "diag"): self.tips[key].set_tooltip_text(t["tip" + key])
        self.diag.set_label(t["diag"]); self.advanced.set_label("⚙ " + t["advanced"])
        self.mode.remove_all()
        for i in t["modes"]: self.mode.append_text(i)
        self.mode.set_active(cfg["mode"])
        for b in self.browse: b.set_label(t["browse"])
        self.play.set_label(t["play"]); head = HEADER[current_lang()]
        self.author.set_label(head[0] + ": Adam Konarzycki (AD-KOMTEL)")
        self.grimes.set_label(head[1] + " by Grimes")
        self.busy = False; self.changed()

    def fill_files(self):
        try: make_addon_folders()
        except OSError as e: print("Real Seasons:", e)
        files = season_files()
        if files == getattr(self, "listed", None): return
        self.listed = files
        was, self.busy = self.busy, True
        self.season.remove_all()
        for name in files: self.season.append(name, display(name))
        if cfg["file"] not in files: cfg["file"] = files[0] if files else ""
        self.season.set_active_id(cfg["file"])
        self.busy = was

    def changed(self, widget=None, restart=False):
        if self.busy: return
        for k, e in self.entries.items(): cfg[k] = e.get_text()
        cfg.update(mode=self.mode.get_active(), days=self.days.get_value_as_int())
        if widget is self.season: cfg["file"] = self.season.get_active_id() or ""
        self.fill_files()
        if restart:
            cfg["gamebase"] = game_days() or -1
            cfg["start"] = datetime.date.today().isoformat()
        cfg["lutris"] = self.games.get_active_id() or ""
        t, m = T[current_lang()], cfg["mode"]
        self.days.set_sensitive(m in (1, 2)); self.season.set_sensitive(m > 0)
        self.busy = True   # pokaż plik wybrany przez datę, nie zmieniając ustawienia
        self.season.set_active_id(season() if m == 0 else cfg["file"])
        self.busy = False
        miss = None
        if not os.path.isfile(cfg["exe"]): miss = t["exe"]
        elif not os.path.isdir(cfg["mod"]): miss = t["mod"]
        elif not cfg["lutris"]: miss = t["lutris"] if self.commands else t["nolutris"]
        elif m < 0: miss = t["mode"]
        elif season() is None: miss = "seasons-ats/01 Frosty Winter/*.scs"
        self.play.set_sensitive(miss is None)
        self.info.set_text(t["todo"] + miss.rstrip(":：") if miss else t["ready"] + display(season()) + ("\n⚠ " + t["nosave"] if m == 2 and not game_days() else ""))

    def pick(self, _, key):
        action = Gtk.FileChooserAction.OPEN if key == "exe" else Gtk.FileChooserAction.SELECT_FOLDER
        d = Gtk.FileChooserNative.new(T[current_lang()][key], self, action, None, None)
        if d.run() == Gtk.ResponseType.ACCEPT: self.entries[key].set_text(d.get_filename())
        d.destroy()

    def message(self, text):
        d = Gtk.MessageDialog(transient_for=self, modal=True, buttons=Gtk.ButtonsType.OK, text=text)
        d.run(); d.destroy()

    def safe(self, action):
        try: action()
        except Exception as e: ERRORS.append(repr(e)); self.message(T[current_lang()]["err"] + str(e))

    def choose_main(self, season_id):
        """W folderze jest kilka plików: gracz wybiera główny, wybór jest pamiętany."""
        folder = season_folder(season_id)
        d = Gtk.Dialog(title=folder.name, transient_for=self, modal=True)
        d.add_button("OK", Gtk.ResponseType.OK)
        combo = Gtk.ComboBoxText()
        for f in main_files(season_id): combo.append(f.name, f.name)
        combo.set_active(0); d.get_content_area().add(combo); d.show_all()
        result = None
        if d.run() == Gtk.ResponseType.OK:
            cfg["main"][folder.name] = combo.get_active_id(); result = folder/combo.get_active_id()
        d.destroy()
        return result

    def start_game(self):
        if subprocess.run(["pgrep", "-f", "[a]mtrucks"], capture_output=True).returncode == 0:
            return self.message(T[current_lang()]["running"])
        exe = Path(cfg["exe"])
        current = season()
        if current is None: return
        source = main_file(current) or self.choose_main(current)
        if source is None: return
        shutil.copyfile(source, Path(cfg["mod"])/"Real Seasons - ATS.scs")
        proton = exe.suffix.lower() == ".exe"
        sync_addons(current)
        remove_plugin()
        subprocess.Popen(self.commands[cfg["lutris"]], env=system_env(),
                         start_new_session=True)
        self.close()

def apply_theme(dark):
    Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", dark)

def follow_system_theme():
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        portal = ("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop", "org.freedesktop.portal.Settings")
        def changed(_c, _s, _p, _i, _n, params):
            ns, key, value = params.unpack()
            if key == "color-scheme": apply_theme(value == 1)
        bus.signal_subscribe(portal[0], portal[2], "SettingChanged", portal[1], None, 0, changed)
        value = bus.call_sync(*portal, "Read", GLib.Variant("(ss)", ("org.freedesktop.appearance", "color-scheme")),
                              None, 0, 2000, None).unpack()[0]
        apply_theme(value == 1)
    except GLib.Error:
        pass   # brak portalu: zostaje motyw GTK
    return bus if 'bus' in locals() else None

css = Gtk.CssProvider()
css.load_from_data(b"window.simple #link { font-size: 15pt; } window.simple #notice { font-size: 13pt; } window.simple #info { font-size: 24pt; font-weight: bold; } window.simple #play { font-size: 26pt; min-height: 70px; } window.simple #adv { font-size: 15pt; } window { font-family: sans-serif; font-size: 13pt; } #notice { font-size: 10pt; } #link { font-size: 10pt; color: #2a7fff; text-decoration: underline; padding: 0; } #play { background-image: none; background-color: #32cd32; color: black; font-weight: bold; } #play:disabled { background-color: #808080; }")
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
bus = follow_system_theme()
def show_terms():
    """Regulamin trzeba przewinąć do końca i zaakceptować; inaczej program się zamyka."""
    lang = current_lang(); t = T[lang]
    d = Gtk.Dialog(title="Real Seasons – " + t["terms"]); d.set_resizable(False)
    d.set_icon_from_file(str(HERE/"icon.png"))
    view = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD,
                        left_margin=10, right_margin=10)
    scroll = Gtk.ScrolledWindow(); scroll.add(view); scroll.set_size_request(660, 400)
    other = Gtk.Button(); check = Gtk.CheckButton(label=t["agree"])
    box = d.get_content_area(); box.set_spacing(8); box.set_border_width(10)
    for w in (other, scroll, check): box.pack_start(w, w is scroll, w is scroll, 0)
    d.add_button(t["leave"], Gtk.ResponseType.CANCEL)
    accept = d.add_button(t["accept"], Gtk.ResponseType.OK); accept.set_sensitive(False)
    state = {"lang": "pl" if lang == "pl" else "en", "read": False}

    def load(*_):
        view.get_buffer().set_text((HERE/f"terms_{state['lang']}.txt").read_text(encoding="utf-8"))
        other.set_label("English" if state["lang"] == "pl" else "Polski")

    def switch(*_):
        state["lang"] = "en" if state["lang"] == "pl" else "pl"; load()

    def update(*_):
        a = scroll.get_vadjustment()
        if a.get_upper() > 100 and a.get_value() + a.get_page_size() >= a.get_upper() - 4: state["read"] = True
        check.set_sensitive(state["read"]); accept.set_sensitive(state["read"] and check.get_active())

    other.connect("clicked", switch); check.connect("toggled", update)
    load(); d.show_all()
    while Gtk.events_pending(): Gtk.main_iteration()
    scroll.get_vadjustment().connect("value-changed", update)
    scroll.get_vadjustment().connect("changed", update)
    update()
    result = d.run() == Gtk.ResponseType.OK
    d.destroy()
    return result

if cfg["accepted"] < TERMS_VERSION:
    if not show_terms(): raise SystemExit(0)
    cfg["accepted"] = TERMS_VERSION
    CFG.write_text(json.dumps(cfg), encoding="utf-8")

install_shortcut()
try:
    remove_physics()
    if subprocess.run(["pgrep", "-f", "[a]mtrucks"], capture_output=True).returncode != 0: remove_plugin()
except OSError as e: print("Real Seasons:", e)
win = App()
def quit_app(*_):
    try: CFG.write_text(json.dumps(cfg), encoding="utf-8")
    finally: Gtk.main_quit()
win.connect("destroy", quit_app)
win.fix_size()
win.show_advanced(False)
win.show()
GLib.idle_add(win.autodetect)
Gtk.main()
