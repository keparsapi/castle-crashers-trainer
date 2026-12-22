# Castle Crashers Trainer

Unlocks all 32 heroes in a Castle Crashers save, for a Steam copy or an
OnlineFix copy. If the copy has no save yet, it writes one, so the heroes are
there on the very first start.

One Python file. One small window. No memory patching, no DLL, no process
hooking: it edits two files that the game reads.

## What it does

- **Unlocks all 32 heroes** in `cc_save.dat`.
- **Gives 1,000,000 gold** to every hero record in `cc_save.dat`.
- **Raises the hero list** in `data/game/select.pak` from 4 to 32, so every
  unlocked hero appears on the character select screen.
- **Writes a new save** when the copy has never saved. The game makes its first
  save only after the first level; this skips that.
- **Restores** the original save and `select.pak` from `backup/` next to the
  program.

## Use

1. Close the game. It writes its save when it exits.
2. Start the trainer.
3. Press **Browse...** and pick the Castle Crashers folder (the one with
   `castle.exe`).
4. Pick **Save type**. **Auto (detect)** uses OnlineFix when the folder holds
   `OnlineFix.dll`, Steam otherwise.
5. Press **Unlock all heroes** and/or **Give 1,000,000 gold**, then **Start game**.

## Run it

```
pip install pycryptodome
python trainer.py
```

Build a single exe:

```
pip install pyinstaller pycryptodome
pyinstaller -F -w trainer.py
```

The exe lands in `dist/`. Put the `backup/` folder next to it if you want
**Restore original files** to find old copies.

## Which save it edits

| Copy | Save file |
| --- | --- |
| Steam | `<steam>/userdata/<account>/204360/remote/cc_save.dat` |
| OnlineFix | `C:\Users\Public\Documents\OnlineFix\204360\Saves\cc_save.dat` |

An OnlineFix copy tells Steam a fake app id, so the game saves outside Steam's
folder. See [TECHNICAL.md](TECHNICAL.md) for the file format, the keys and the
exact bytes that change.

## Notes

- Works on the single-player save. It does not touch the running game.
- The game clears one hero slot when it saves itself. Press **Unlock all
  heroes** again if that hero is missing.
- The starter save inside `trainer.py` comes from a real profile. It has no
  story progress.
