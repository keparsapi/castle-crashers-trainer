"""Castle Crashers trainer - one file.

Unlocks every hero in the save of the copy you pick, and raises the hero list
in data/game/select.pak.  A copy with no save gets a valid one, so the heroes
are there on the first start.

Build: pyinstaller -F -w trainer.py
"""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from Crypto.Cipher import Blowfish   # only dependency, bundled by pyinstaller

TITLE = "Castle Crashers Trainer"
HERE = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
BACKUP = HERE / "backup"
SETTINGS = HERE / "settings.json"

APP_ID = 204360
STEAM_BASE = 76561197960265728
SLOTS, SLOT_AT, SLOT_LEN = 32, 0x40, 0x30
CHAR_SLOTS = 42            # every hero record in the save: 32 + 10 addons
GOLD_AT = 0x13             # 4 bytes, big-endian, inside a hero slot
GOLD = 1_000_000
PRESETS = {"auto": "Auto (detect)", "steam": "Steam", "onlinefix": "OnlineFix"}

# A real save written by the game (decrypted, 2128 bytes) with no heroes yet.
TEMPLATE = base64.b64decode(
    "AQgJCQECgg+ebHwORgAAAAAOYBPDCIQ6SGy8Da8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAIAAAAAAtQMAAQEBAQEAAAEAAAAAAAABAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAIAAAAAAABkAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAIAW"
    "AAAjQDkaEQcPBv//AQAAAA8AB8PTAQAAAAEHDQAAAAAAAAAAAAAAAAAAAAAAAIAAAAAAADgA"
    "AQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAIAAAAAAAAIAAQEBAQAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABMAAQEBAQAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAoAAQEBAQAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABIAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAACIAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAIAAAAAAABsAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAIAAAAAAAC8AAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAACQAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAwA"
    "AQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACEAAQEBAQAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA8AAQEBAQAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA8AAQEBAQAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAYAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAC0AAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAABoAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAADkAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAACsAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABQA"
    "AQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAIAAQEBAQAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACMAAQEBAQAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB8AAQEBAQAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADAAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAADIAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAEQAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAD8AAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAIAZ"
    "AAAsUEYbDQsOCv//AQAAAA8ABV2OAQAAAAEKAgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAFQA"
    "AQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAFYAAQEBAQAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAANYAAQEBAQAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAANYAAQEBAQAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAANYAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAANYAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAANYAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAANYAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAANYAAQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAANYA"
    "AQEBAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAANYAAQEBAQAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAANYAAQEBAQAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAEFEV1MBAkYgEDEyGzdBU0QJSAYFNgAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAWj0EAA=="
)

# ---------------------------------------------------------------- pak crypto
# Blowfish key for a .pak entry, from its name and length (ethteck, MIT).
KEYSTRINGS = [
    bytes.fromhex("1bbf18cc865df42507c3e5b3b9045a14d7fc4c868d4acb8f"),
    bytes.fromhex("24534a1eda06855f7ac1b68a764120cb1fce61d6ad746b0f"),
    bytes.fromhex("77821e5489d787b605f964cc570bcf8bf8d235809cbf9e19"),
    bytes.fromhex("5a8d84206e90fb911f48e0eec203a2af602f93d6a8502ce2"),
]
SWAP = [[8, 10, 12, 17], [1, 2, 10, 15], [0, 9, 12, 16], [5, 6, 11, 14]]


def pak_key(name, size):
    crc = 0
    for ch in name:
        crc = (crc * 0x25 + ord(ch)) & 0xFFFFFFFF
    v = (size // 16) % 16
    key = bytearray(KEYSTRINGS[v % 4][:18])
    for i in SWAP[v // 4]:
        key[i] = crc & 0xFF
        crc >>= 8
    return bytes(key)


def _swap_words(data):
    out = bytearray(data)
    for i in range(0, len(out) - 3, 4):
        out[i:i + 4] = out[i:i + 4][::-1]
    return bytes(out)


def bf(key, data, decrypt):
    """Blowfish ECB; the game uses little-endian words, pycryptodome big-endian."""
    c = Blowfish.new(key, Blowfish.MODE_ECB)
    body = _swap_words(data)
    return _swap_words(c.decrypt(body) if decrypt else c.encrypt(body))


def pak_sum(data):
    r, w = 0, 0xD971
    for b in data:
        t = b ^ (w >> 8)
        w = (0x58BF + 0xCE6D * (w + t)) & 0xFFFF
        r = (r + t) & 0xFFFFFFFF
    return r


# ---------------------------------------------------------------- save crypto
def save_key(sid):
    lo, hi = sid & 0xFFFFFFFF, (sid >> 32) & 0xFFFFFFFF
    key = bytearray(24)
    for off, val in ((0, 0xB9128343), (4, 0x7E636609), (8, 0x127AAC36), (12, 0x563E6167)):
        struct.pack_into("<I", key, off, val)
    q = 0x019FD45372723839
    struct.pack_into("<I", key, 16, q & 0xFFFFFFFF)
    struct.pack_into("<I", key, 20, (q >> 32) & 0xFFFFFFFF)
    struct.pack_into("<H", key, 0, (hi >> 16) & 0xFFFF)
    struct.pack_into("<H", key, 5, (lo >> 16) & 0xFFFF)
    struct.pack_into("<H", key, 15, lo & 0xFFFF)
    struct.pack_into("<H", key, 19, hi & 0xFFFF)
    return bytes(key)


def save_sum(data):
    a = b = 0
    u = 0xD971
    i = 0
    while i + 1 < len(data):
        x = ((u >> 8) ^ data[i]) & 0xFF
        s = (((x + u) & 0xFFFF) * 0xCE6D + 0x58BF) & 0xFFFF
        a += x
        y = ((s >> 8) ^ data[i + 1]) & 0xFF
        u = (((y + s) & 0xFFFF) * 0xCE6D + 0x58BF) & 0xFFFF
        b += y
        i += 2
    z = ((u >> 8) ^ data[i]) & 0xFF if i < len(data) else 0
    return (a + b + z) & 0xFFFFFFFF


def valid_save(plain):
    if len(plain) != 0x850:
        return False
    if struct.unpack_from("<I", plain, len(plain) - 4)[0] != save_sum(plain[:-4]):
        return False
    return all(plain[SLOT_AT + i * SLOT_LEN] in (0, 0x80) for i in range(SLOTS))


# ---------------------------------------------------------------- save paths
def onlinefix_save(app_id=APP_ID):
    public = Path(os.environ.get("PUBLIC", r"C:\Users\Public"))
    return public / "Documents" / "OnlineFix" / str(app_id) / "Saves" / "cc_save.dat"


def steam_roots():
    """Steam folders, from the registry and from libraryfolders.vdf."""
    roots = []
    try:
        import winreg
        for hive, sub, val in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                               (winreg.HKEY_LOCAL_MACHINE,
                                r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(hive, sub) as k:
                    roots.append(Path(str(winreg.QueryValueEx(k, val)[0]).replace("/", "\\")))
            except OSError:
                pass
    except ImportError:
        pass
    roots.append(Path(r"C:\Program Files (x86)\Steam"))
    libs = list(roots)
    for r in roots:
        vdf = r / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            text = vdf.read_text(errors="replace")
            libs += [Path(p.replace("\\\\", "\\"))
                     for p in re.findall(r'"path"\s*"([^"]+)"', text)]
    return [p for i, p in enumerate(libs) if p not in libs[:i]]


def steam_saves():
    """Every cc_save.dat under userdata."""
    found = []
    for lib in steam_roots():
        ud = lib / "userdata"
        if not ud.is_dir():
            continue
        for d in sorted(ud.iterdir()):
            p = d / str(APP_ID) / "remote" / "cc_save.dat"
            if p.is_file() and p not in found:
                found.append(p)
    return found


def steam_ids():
    """SteamID64 of this machine, then the accounts with a userdata folder."""
    ids = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Valve\Steam\ActiveProcess") as k:
            acct = winreg.QueryValueEx(k, "ActiveUser")[0]
        if acct:
            ids.append(STEAM_BASE + int(acct))
    except (ImportError, OSError, ValueError):
        pass
    for p in steam_saves():
        acct = int(p.parents[2].name) if p.parents[2].name.isdigit() else 0
        if acct and STEAM_BASE + acct not in ids:
            ids.append(STEAM_BASE + acct)
    return ids


def kind_of(folder, preset):
    if preset in ("steam", "onlinefix"):
        return preset
    return "onlinefix" if folder and (Path(folder) / "OnlineFix.dll").is_file() else "steam"


def target_path(folder, preset):
    """The save file this copy reads and writes."""
    if kind_of(folder, preset) == "onlinefix":
        return onlinefix_save()
    found = steam_saves()
    if found:
        return found[0]
    ids = steam_ids()
    if not ids:
        return None
    return (steam_roots()[0] / "userdata" / str(ids[0] - STEAM_BASE)
            / str(APP_ID) / "remote" / "cc_save.dat")


def read_save(folder, preset):
    path = target_path(folder, preset)
    if not path or not path.is_file():
        return None
    raw = path.read_bytes()
    for sid in steam_ids():
        plain = bf(save_key(sid), raw, decrypt=True)
        if valid_save(plain):
            return {"path": path, "sid": sid, "plain": plain}
    return None


def backup_file(path):
    """Keep the first copy of a file that the trainer changes."""
    BACKUP.mkdir(parents=True, exist_ok=True)
    dest = BACKUP / f"{path.name}.{hashlib.sha1(str(path).lower().encode()).hexdigest()[:8]}.orig"
    if not dest.exists():
        shutil.copy2(path, dest)
    return dest


def unlock(folder, preset):
    """Unlock all 32 heroes; write a new save when the copy has none."""
    path = target_path(folder, preset)
    if path is None:
        raise RuntimeError("No Steam folder found. Pick the OnlineFix save type.")
    ids = steam_ids()
    if not ids:
        raise RuntimeError("No Steam account found to build the save key.")
    save = read_save(folder, preset)
    if save:
        sid, plain = save["sid"], bytearray(save["plain"])
        backup_file(path)
    else:
        sid, plain = ids[0], bytearray(TEMPLATE)
    changed = 0
    for i in range(SLOTS):
        off = SLOT_AT + i * SLOT_LEN
        if plain[off] != 0x80:
            plain[off] = 0x80
            changed += 1
    struct.pack_into("<I", plain, len(plain) - 4, save_sum(bytes(plain[:-4])))
    if not valid_save(bytes(plain)):
        raise RuntimeError("The rebuilt save failed its check.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bf(save_key(sid), bytes(plain), decrypt=False))
    note = f"{changed} unlocked (32 total)" if save else "new save written, 32 heroes"
    return f"{path}\n{note}"


def give_gold(folder, preset, amount=GOLD):
    """Give `amount` gold to every hero record in the save."""
    path = target_path(folder, preset)
    if path is None:
        raise RuntimeError("No Steam folder found. Pick the OnlineFix save type.")
    save = read_save(folder, preset)
    if save:
        sid, plain = save["sid"], bytearray(save["plain"])
        backup_file(path)
    else:
        ids = steam_ids()
        if not ids:
            raise RuntimeError("No Steam account found to build the save key.")
        sid, plain = ids[0], bytearray(TEMPLATE)
    for i in range(CHAR_SLOTS):
        struct.pack_into(">I", plain, SLOT_AT + i * SLOT_LEN + GOLD_AT, amount)
    struct.pack_into("<I", plain, len(plain) - 4, save_sum(bytes(plain[:-4])))
    if not valid_save(bytes(plain)):
        raise RuntimeError("The rebuilt save failed its check.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bf(save_key(sid), bytes(plain), decrypt=False))
    return f"{path}\n{amount:,} gold on {CHAR_SLOTS} heroes"


# ---------------------------------------------------------------- select.pak
def select_path(folder):
    return Path(folder) / "data" / "game" / "select.pak"


def read_pak(path):
    with zipfile.ZipFile(path) as z:
        info = z.infolist()[0]
        name, blob = info.filename.upper(), z.read(info)
    plain = bf(pak_key(name, len(blob)), blob, decrypt=True)
    size, offset = struct.unpack_from("<II", plain, 0x10)
    return name, plain, plain[offset:offset + size]


def write_pak(path, name, header, swf):
    hdr = bytearray(header[:0x80])
    struct.pack_into("<II", hdr, 0x10, len(swf), 0x80)
    data = bytearray(hdr) + swf
    while len(data) % 4:
        data.append(0xCD)
    data += b"\x14\0\0\0\x01\0\0\0"
    pad = 0
    while len(data) % 16:
        data.append(0)
        pad += 1
    data += struct.pack("<I", pad + 8)
    data += struct.pack("<I", pak_sum(bytes(data) + b"\0\0\0\0"))
    blob = bf(pak_key(name, len(data)), bytes(data), decrypt=False)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        z.writestr(name, blob)
    path.write_bytes(buf.getvalue())


def max_id(swf):
    """Offset of the roster limit (`var _loc6_ = 4`), or -1."""
    head = bytes.fromhex("96050007")
    tail = bytes.fromhex("87010006179609")   # StoreRegister 1; Play; Pop; Push c
    i = swf.find(head)
    while i >= 0:
        n = struct.unpack_from("<i", swf, i + 4)[0]
        if swf[i + 8:i + 8 + len(tail)] == tail and 0 <= n < 500:
            return i
        i = swf.find(head, i + 1)
    return -1


def patch_select(folder):
    pak = select_path(folder)
    if not pak.is_file():
        return "select.pak not found"
    name, plain, swf = read_pak(pak)
    i = max_id(swf)
    if i < 0:
        return "select.pak: hero limit not found"
    old = struct.unpack_from("<i", swf, i + 4)[0]
    if old == SLOTS:
        return f"select.pak already lists {SLOTS} heroes"
    backup_file(pak)
    patched = bytearray(swf)
    patched[i + 4] = SLOTS
    write_pak(pak, name, plain, bytes(patched))
    if read_pak(pak)[2] != bytes(patched):
        raise RuntimeError("the rebuilt select.pak failed its check")
    return f"select.pak: hero list {old} -> {SLOTS}"


def restore(folder, preset):
    """Put the first copies of the save and select.pak back."""
    done = []
    for path in (target_path(folder, preset), select_path(folder)):
        if not path:
            continue
        dest = BACKUP / f"{path.name}.{hashlib.sha1(str(path).lower().encode()).hexdigest()[:8]}.orig"
        if dest.is_file():
            shutil.copy2(dest, path)
            done.append(path.name)
    if not done:
        raise RuntimeError("No backup found for this folder.")
    return "restored: " + ", ".join(done)


def report(folder, preset):
    path = target_path(folder, preset)
    head = f"Save type: {PRESETS[kind_of(folder, preset)]}"
    if not path:
        return head + "\nNo Steam folder found."
    save = read_save(folder, preset)
    if not save:
        return f"{head}\nNo save yet. Unlock writes one here:\n{path}"
    n = sum(1 for i in range(SLOTS) if save["plain"][SLOT_AT + i * SLOT_LEN] == 0x80)
    line = f"{head}\nSave: {path}\nHeroes unlocked: {n} of {SLOTS}"
    golds = {struct.unpack_from(">I", save["plain"], SLOT_AT + i * SLOT_LEN + GOLD_AT)[0]
             for i in range(CHAR_SLOTS)}
    if golds == {GOLD}:
        line += f"\nGold on all {CHAR_SLOTS} heroes: {GOLD:,}"
    if folder:
        names = 0
        try:
            pak = read_pak(select_path(folder))[2]
            i = max_id(pak)
            names = struct.unpack_from("<i", pak, i + 4)[0] if i >= 0 else 0
        except Exception:
            pass
        line += f"\nHero list in the select screen: {names or 'select.pak missing'}"
    return line


# ---------------------------------------------------------------- window
class Trainer(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(TITLE)
        self.resizable(False, False)
        self.configure(bg="#1b1b1f")
        try:
            self.cfg = json.loads(SETTINGS.read_text())
        except Exception:
            self.cfg = {}
        self.folder = tk.StringVar(value=self.cfg.get("folder", ""))
        self.preset = tk.StringVar(
            value=PRESETS.get(self.cfg.get("preset", "auto"), PRESETS["auto"]))
        self._build()
        self.refresh()

    def _build(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        bg = "#1b1b1f"
        s.configure("TFrame", background=bg)
        s.configure("TLabel", background=bg, foreground="#e8e8ea", font=("Segoe UI", 9))
        s.configure("Head.TLabel", font=("Segoe UI Semibold", 15),
                    foreground="#f3d08a", background=bg)
        s.configure("Sub.TLabel", foreground="#9a9aa2", background=bg,
                    font=("Segoe UI", 8))
        s.configure("TButton", font=("Segoe UI", 9), padding=7)

        f = ttk.Frame(self, padding=18)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="CASTLE CRASHERS", style="Head.TLabel").pack(anchor="w")
        ttk.Label(f, text="Unlock every hero in the save of the game you pick",
                  style="Sub.TLabel").pack(anchor="w", pady=(0, 12))

        ttk.Label(f, text="Game folder", style="Sub.TLabel").pack(anchor="w")
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(2, 12))
        tk.Entry(row, textvariable=self.folder, width=40, bg="#2a2a31", fg="#f0f0f0",
                 insertbackground="#f0f0f0", relief="flat").pack(side="left", fill="x",
                                                                 expand=True)
        ttk.Button(row, text="Browse...", command=self.browse).pack(side="left", padx=(6, 0))

        ttk.Label(f, text="Save type", style="Sub.TLabel").pack(anchor="w")
        box = ttk.Combobox(f, textvariable=self.preset, state="readonly",
                           values=list(PRESETS.values()))
        box.pack(fill="x", pady=(2, 12))
        box.bind("<<ComboboxSelected>>", self.changed)

        for text, cmd in (("Unlock all heroes", self.do_unlock),
                          ("Give 1,000,000 gold to everyone", self.do_gold),
                          ("Restore original files", self.do_restore),
                          ("Start game", self.do_start)):
            ttk.Button(f, text=text, command=cmd).pack(fill="x", pady=(0, 6))

        ttk.Label(f, text="Close the game first: it writes its save on exit.\n"
                          "A copy that was never played has no save yet. Unlock\n"
                          "writes one with every hero, so they work at first start.",
                  style="Sub.TLabel", justify="left", wraplength=420).pack(anchor="w",
                                                                           pady=(8, 8))
        self.status = ttk.Label(f, text="", style="Sub.TLabel", justify="left",
                                wraplength=420)
        self.status.pack(anchor="w")

    # -- helpers
    def _folder(self):
        text = self.folder.get().strip().strip('"')
        return Path(text) if text else None

    def _preset(self):
        return next((k for k, v in PRESETS.items() if v == self.preset.get()), "auto")

    def _save_cfg(self):
        self.cfg.update(folder=self.folder.get(), preset=self._preset())
        try:
            SETTINGS.write_text(json.dumps(self.cfg, indent=1))
        except OSError:
            pass

    def refresh(self):
        try:
            self.status.configure(text=report(self._folder(), self._preset()))
        except Exception as exc:
            self.status.configure(text=f"Cannot read the save: {exc}")

    # -- actions
    def browse(self):
        chosen = filedialog.askdirectory(title="Pick the Castle Crashers folder")
        if chosen:
            self.folder.set(chosen)
            self._save_cfg()
            self.refresh()

    def changed(self, _event=None):
        self._save_cfg()
        self.refresh()

    def do_unlock(self):
        try:
            msg = unlock(self._folder(), self._preset()) + "\n\n" + patch_select(self._folder())
            messagebox.showinfo(TITLE, msg + "\n\nStart the game.")
            self.refresh()
        except Exception as exc:
            messagebox.showerror(TITLE, str(exc))

    def do_gold(self):
        try:
            msg = give_gold(self._folder(), self._preset())
            messagebox.showinfo(TITLE, msg + "\n\nStart the game.")
            self.refresh()
        except Exception as exc:
            messagebox.showerror(TITLE, str(exc))

    def do_restore(self):
        if not messagebox.askyesno(TITLE, "Put the original save and select.pak back?"):
            return
        try:
            messagebox.showinfo(TITLE, restore(self._folder(), self._preset()))
            self.refresh()
        except Exception as exc:
            messagebox.showerror(TITLE, str(exc))

    def do_start(self):
        folder = self._folder()
        if not folder or not (folder / "castle.exe").is_file():
            messagebox.showerror(TITLE, "castle.exe is not in that folder")
            return
        subprocess.Popen([str(folder / "castle.exe")], cwd=str(folder))

if __name__ == "__main__":
    Trainer().mainloop()
