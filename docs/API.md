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
| `GET /devices` | `{serial, message, adb}`: whether a phone is connected and whether ADB is installed |
| `POST /setup/adb` | Download Google's platform-tools into the data folder (a job) |
| `POST /checkup` | CHECK and Advice from one read of the phone: `{report, advice, saved, text}`; the text report is saved to `reports/` |
| `POST /check` | CHECK report only |
| `GET /advice` | Runs a CHECK, then returns findings, ranked suggestions and a `plan` you can POST to `/fix` as-is |
| `POST /advice/feedback` | `{"action": "recompile", "accepted": false}`: tells the advisor whether a suggestion was useful |
| `GET /plan` | Apps FIX can remove or restrict (`ticked`, `unticked`) and the default speed-ups (`actions`) |
| `POST /fix` | `{remove, restrict, actions}`: only items `/plan` offered are accepted (a job) |
| `POST /undo` | Restore everything FIX changed (a job) |
| `POST /deepclean/scan` | Deletable items with sizes |
| `POST /deepclean/clean` | `{paths}`: only paths the safety rules allow are accepted (a job) |
| `GET /jobs/{id}` | `{status, log, results}` of a job; `status` is `running`, `done` or `error` |
| `GET /reports` | Names of saved reports |

Errors come back as `{"error": "..."}`. A missing phone is `409`.
