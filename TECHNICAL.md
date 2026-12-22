# How it works

The trainer changes two files that the game reads at startup. It never touches
a running process.

1. `cc_save.dat` - one byte per hero slot for the unlock flag, and 4 bytes per
   hero slot for gold.
2. `data/game/select.pak` - one 32-bit number: the length of the hero list.

Everything below is exact: offsets, keys, byte patterns.

---

## 1. The save file

Size is 2128 bytes (`0x850`). It is Blowfish-encrypted as a whole.

| Offset | Size | Content |
| --- | --- | --- |
| `0x000` | `0x40` | header (profile name, last level, checksum block) |
| `0x040` | `32 * 0x30` | 32 hero slots (`0x600` bytes) |
| `0x640` | `10 * 0x30` | 10 addon hero records (`0x40 + 42 * 0x30 = 0x820`) |
| `0x820` | `0x2C` | key binds |
| `0x84C` | 4 | checksum, little-endian 32-bit |

### Hero slot

Each slot is `0x30` bytes at `0x40 + i * 0x30`.

| Offset in slot | Meaning |
| --- | --- |
| `+0x00` | **unlock flag**: `0x80` = unlocked, `0x00` = locked |
| `+0x01` | level - 1 |
| `+0x02` .. `+0x05` | experience, big-endian |
| `+0x06` | weapon |
| `+0x07` | animal type |
| `+0x08` .. `+0x0B` | strength, defense, magic, agility |
| `+0x0C` .. `+0x0E` | normal level unlocks |
| `+0x0F` .. `+0x11` | health potions, bombs, beefies |
| `+0x12` | relic unlocks (8 bits) |
| `+0x13` .. `+0x16` | **gold**, big-endian 32-bit |
| `+0x17` | insane mode |
| `+0x18` .. `+0x1A` | insane level unlocks |

**Unlock all heroes** sets `+0x00 = 0x80` for all 32 slots and nothing else.
**Give 1,000,000 gold** sets `+0x13 .. +0x16` (big-endian `00 0F 42 40`) in all
42 hero records (`0x40` to `0x820`), then recomputes the checksum.

### Checksum

The last 4 bytes are the checksum of bytes `0` .. `0x84B`. If it is wrong the
game ignores the save. The algorithm works on 16-bit pairs with the seed
`0xD971`:

```
a = b = 0, u = 0xD971, i = 0
while i + 1 < len(data):
    x = ((u >> 8) ^ data[i]) & 0xFF
    s = (((x + u) & 0xFFFF) * 0xCE6D + 0x58BF) & 0xFFFF
    a += x
    y = ((s >> 8) ^ data[i + 1]) & 0xFF
    u = (((y + s) & 0xFFFF) * 0xCE6D + 0x58BF) & 0xFFFF
    b += y
    i += 2
if i < len(data): z = ((u >> 8) ^ data[i]) & 0xFF
return (a + b + z) & 0xFFFFFFFF
```

### Encryption key

Blowfish ECB, 256-bit, key derived from the SteamID64 of the account:

```
lo = sid & 0xFFFFFFFF          hi = sid >> 32
key = 24 bytes, starting as four 32-bit words:
      0xB9128343, 0x7E636609, 0x127AAC36, 0x563E6167
      then 0x019FD45372723839 at bytes 16..23
key[0..1]  = (hi >> 16) & 0xFFFF      key[5..6]  = (lo >> 16) & 0xFFFF
key[15..16]= lo & 0xFFFF             key[19..20]= hi & 0xFFFF
```

The game's Blowfish works on little-endian words. PyCryptodome works on
big-endian ones, so every 4-byte group is reversed before and after the
encrypt/decrypt call.

The account id comes from
`HKCU\Software\Valve\Steam\ActiveProcess\ActiveUser`;
`SteamID64 = 76561197960265728 + id`.

### Where the save is

| Copy | Path | Why |
| --- | --- | --- |
| Steam | `<steam>/userdata/<account>/204360/remote/cc_save.dat` | normal Steam Cloud path |
| OnlineFix | `C:\Users\Public\Documents\OnlineFix\204360\Saves\cc_save.dat` | OnlineFix gives Steam a fake app id, so Steam's folder is skipped |

`<steam>` comes from the registry (`SteamPath`, `InstallPath`) plus every
`"path"` in `steamapps/libraryfolders.vdf`.

### A new save

A copy that was never played has no file at all: the game writes its first save
only after the first level. The trainer carries one 2128-byte decrypted save in
`trainer.py` as base64. When no save is found it uses that, sets the 32 flags,
recomputes the checksum, encrypts with the account key, makes the folder and
writes the file. The game then loads it as its own.

---

## 2. The hero list in select.pak

`select.pak` is a ZIP with **one stored entry**. The entry is Blowfish-encrypted
and holds a `0x80`-byte container header plus `SELECT.swf`.

### Container

| Offset | Meaning |
| --- | --- |
| `0x10` | SWF size |
| `0x14` | SWF offset (`0x80`) |

Footer: pad to 4 with `0xCD`, then `14 00 00 00 01 00 00 00`, pad to 16, a
32-bit pad count `+ 8`, then a 32-bit checksum.

Pak checksum (different from the save one):

```
r = 0, w = 0xD971
for b in data:
    t = b ^ (w >> 8)
    w = (0x58BF + 0xCE6D * (w + t)) & 0xFFFF
    r = (r + t) & 0xFFFFFFFF
```

### Pak key

Derived from the entry name and its length:

```
crc = 0
for ch in name.upper(): crc = (crc * 0x25 + ord(ch)) & 0xFFFFFFFF
v   = (size // 16) % 16
key = KEYSTRINGS[v % 4][:18]
for i in SWAP[v // 4]: key[i] = next crc byte
```

`KEYSTRINGS` holds four 24-byte constants, `SWAP` four lists of four byte
positions (follows Ethan Roseman's MIT-licensed RE of the game).

### The patch

`SELECT.swf` builds the roster with `var _loc6_ = 4` and lists heroes `1` ..
`_loc6_`. In AVM1 that compiles to:

```
96 05 00 07 <n:4 bytes>     Push <int n>
87 01 00 06                 StoreRegister 1
17                          Play
96 09 ...                   Push <string>
```

The trainer finds that pattern (with `0 <= n < 500`), overwrites the low byte of
`n` with `32`, and writes the pak back with a fresh checksum. Then it reads the
pak again and compares the SWF, so a bad write is caught.

The same routine reports the current value for the window
(`Hero list in the select screen: 32`).

---

## 3. Limits

- The trainer only writes files. It does not hook the process, patch
  `castle.exe`, or change the app id setup.
- The game rewrites the save when it exits and clears **one** hero slot
  (index 30) on its own. 31 of 32 flags stay. Press **Unlock all heroes**
  again to set it back.
- Fresh and classic art both list the same 32 entries; the game only has art
  for the ones the copy ships with.
- Backups are named `<file>.<first 8 hex of sha1(lowercase full path)>.orig`
  in `backup/` next to the program. No index file.
