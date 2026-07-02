# Get Up

A tiny macOS menu bar app that nudges you to move and toggle your standing desk on a wall-clock schedule.

- **Exercise reminders** every hour on the hour (e.g. 09:00, 10:00, ...) — picks a random short exercise.
- **Desk toggle reminders** every 30 minutes at `:15` and `:45` — alternates sit/stand.
- **Floating panel** in the top-right of the screen, always on top, showing live countdowns.
- **Color alerts** — panel turns bright orange for exercise, bright blue for desk, with the action text and a "Continue" button.
- **Quiet hours** — silent from 19:00 to 08:00.

---

## First-time setup

```bash
cd ~/Documents/projects/get-up
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Run from source (development)

```bash
cd ~/Documents/projects/get-up
source .venv/bin/activate
python get_up.py
```

`Ctrl+C` in the terminal to stop. Use **▶ Trigger exercise now** / **▶ Trigger stand toggle now** from the menu bar to test alerts without waiting.

---

## Build the standalone `.app`

```bash
cd ~/Documents/projects/get-up
source .venv/bin/activate
pip install py2app
python build_icon.py
python setup.py py2app
```

The bundle is at `dist/Get Up.app`. Re-run the last two commands any time you change `get_up.py`.

To clean and rebuild from scratch:

```bash
rm -rf build dist
python build_icon.py
python setup.py py2app
```

---

## Install to /Applications

```bash
mv "dist/Get Up.app" /Applications/
open "/Applications/Get Up.app"
```

---

## Auto-start on login

1. **System Settings** → **General** → **Login Items & Extensions**
2. Under **Open at Login**, click `+`
3. Pick **Get Up** from `/Applications/`

---

## Share with someone else (optional)

```bash
cd dist
zip -r "Get Up.zip" "Get Up.app"
```

Send `Get Up.zip`. On their Mac:

1. Unzip, drag `Get Up.app` to `/Applications/`
2. **First launch:** right-click the app → **Open** → click **Open** on the Gatekeeper warning. (Double-clicking the first time will be blocked because the app is unsigned.) After this, normal double-click works.
3. If macOS still refuses with "damaged or can't be opened":
   ```bash
   xattr -dr com.apple.quarantine "/Applications/Get Up.app"
   ```

---

## Tweaking the schedule

All knobs are at the top of `get_up.py`:

| Constant | Default | Meaning |
|---|---|---|
| `EXERCISE_INTERVAL_MIN` | `60` | Minutes between exercise reminders |
| `EXERCISE_OFFSET_MIN` | `0` | Minute offset from midnight (0 = top of hour) |
| `STAND_INTERVAL_MIN` | `30` | Minutes between desk toggles |
| `STAND_OFFSET_MIN` | `15` | Minute offset (15 = `:15` and `:45`) |
| `ACTIVE_START_HOUR` | `8` | Quiet-hours start (24h, inclusive) |
| `ACTIVE_END_HOUR` | `19` | Quiet-hours end (24h, exclusive) |

The exercise list lives in `EXERCISES` further down — add or remove freely.

After editing, rebuild with `python setup.py py2app` and re-copy to `/Applications/`.

---

## Project layout

```
get-up/
├── get_up.py        # the app
├── build_icon.py    # generates icon.icns from emoji + colored square
├── setup.py         # py2app build config
├── requirements.txt # runtime deps (rumps)
└── README.md
```

---

## Troubleshooting

- **`ModuleNotFoundError: No module named 'rumps'`** — venv isn't active. Run `source .venv/bin/activate` and try again.
- **Menu bar icon hidden behind the notch** — the floating panel still works; use it. To free menu bar space, hide some other status items.
- **Floating panel doesn't appear after an alert** — it's at screen-saver level and configured to stay across all Spaces. If it disappears, the menu bar item has a `Show panel` option to bring it back.
- **`iconutil` not found when running `build_icon.py`** — `iconutil` ships with Xcode Command Line Tools. Install with `xcode-select --install`.
