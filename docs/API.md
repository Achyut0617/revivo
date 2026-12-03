# Engine API

The desktop app talks to the engine through a small local API. You can use it too:

```bash
cd engine && python run.py --api [--port 8765] [--parent-pid P] [--data DIR]
curl -H "X-Revivo-Token: $(cat .revivo/token)" http://127.0.0.1:8765/devices
```

- `--data DIR`: where reports, backups, ADB and `.revivo/` live (default: next to the program).
- `--parent-pid P`: exit when process P is gone (the desktop app passes its own id).

## Safety

- Listens on `127.0.0.1` only.
- A new random token is written to `<data>/.revivo/token` on every start; every request needs it in the
  `X-Revivo-Token` header.
- Requests whose Host isn't `127.0.0.1` or `localhost` are refused, so web pages can't drive it.

## Endpoints

| Call | What it does |
|---|---|
| `GET /version` | `{engine}`: the engine's version |
| `GET /devices` | `{serial, message, adb, devices}`: the phone in use (if any), what to tell the user ("tap Allow", "offline", "pick one"), whether ADB is installed, and every attached device `{serial, state, model}` |
| `POST /select` | `{serial}`: work on that phone when several are connected (only ones that allowed debugging) |
| `POST /wireless/pair` | `{address, code}`: Wireless debugging pairing (IP:port and 6-digit code from "Pair device with pairing code") |
| `POST /wireless/connect` | `{address}`: connect over Wi-Fi to the IP:port on the Wireless debugging screen; that phone becomes the one in use |
| `POST /setup/adb` | Download Google's platform-tools into the data folder (a job) |
| `POST /checkup` | CHECK and Advice from one read of the phone: `{report, advice, saved, text, previous}`; the text report is saved to `reports/`; `previous` is this phone's last `{score, at}` |
| `GET /history` | `{phone, points}`: every CHECK of the most recently checked phone, `{at, score, storage_pct, ram_free_pct, battery_capacity_pct, bloat}` (last 100) |
| `POST /check` | CHECK report only |
| `GET /advice` | Runs a CHECK, then returns findings, ranked suggestions and a `plan` you can POST to `/fix` as-is |
| `POST /advice/feedback` | `{"action": "recompile", "accepted": false}`: tells the advisor whether a suggestion was useful |
| `GET /plan` | Apps FIX can remove or restrict (`ticked`, `unticked`) and the default speed-ups (`actions`) |
| `POST /fix` | `{remove, restrict, actions}`: only items `/plan` offered are accepted (a job) |
| `POST /undo` | Restore everything FIX changed (a job) |
| `POST /deepclean/scan` | Deletable items with sizes |
| `POST /deepclean/clean` | `{paths}`: only paths the safety rules allow are accepted (a job) |
| `GET /jobs/{id}` | `{status, log, results, progress}` of a job; `status` is `running`, `done` or `error`; `progress` is `{done, total}` for FIX, UNDO and DEEP CLEAN |
| `GET /reports` | Names of saved reports (CHECK, FIX, UNDO, DEEP CLEAN) |
| `GET /reports/{name}` | `{name, text}` of one saved report (plain `*.txt` names only) |

Errors come back as `{"error": "..."}`. A missing phone is `409`.
