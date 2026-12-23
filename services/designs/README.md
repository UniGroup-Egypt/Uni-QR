# designs: publish a page from a Python script

https://qr.amrtop.online/d/ : log in, pick a `.py` file, see it in a phone frame, publish, get a link and a QR code.
What a script may do: [`contracts/design-script.md`](../../contracts/design-script.md).
Routes and data: [`contracts/designs-api.md`](../../contracts/designs-api.md).

## Publish from a shell (no studio login)

```bash
python3 services/designs/publish_design.py script.py [images...] [--slug name] [--replace]
```

It runs the script on your machine, sends the result over SSH (needs `.amr/amr.py`) and prints the link.

## Run locally (.NET 10 SDK)

```bash
cd services/designs
echo 'a-long-local-password' | DataDir=/tmp/studio dotnet run -- set-password admin
DataDir=/tmp/studio PathBase=/d dotnet run --urls http://127.0.0.1:5000      # http://127.0.0.1:5000/d/
```

## Test

```bash
python3 -m unittest discover -s services/designs/tests    # set DOTNET=... if dotnet is not on PATH
python3 services/designs/tests/eval_studio.py             # a real browser: upload, publish, scan, attacks
STUDIO_PASSWORD=... python3 services/designs/tests/eval_studio.py --url https://qr.amrtop.online/d/
```

The eval needs `requirements-dev.txt`, Chromium (`playwright install chromium`) and `cdn.jsdelivr.net`.

## Deploy (on the server)

First time only, as administrator:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File E:\Projects\qrhtml\repo\services\designs\deploy\setup-iis.ps1
```

Every release (restarts only the `/d` application, a few seconds):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File E:\Projects\qrhtml\repo\services\designs\deploy\deploy.ps1
```

Set or reset the password:

```powershell
cd E:\Projects\qrhtml\designs-app
Read-Host 'new password' | dotnet Designs.dll set-password admin
```

## Fix things by hand (`E:\Projects\qrhtml\data`)

- **Back to an older version:** in `designs\<slug>\design.json` set `current` to another entry of `versions`.
- **Undo a delete:** rename `designs\<slug>\deleted-*.json` back to `design.json`.
- **Who did what:** `studio.log`. Scans are in the IIS log: `/d/<slug>/` with query `s=qr`.
- **Back up:** copy `data\designs` and `data\auth.json`. `keys\` only signs people out if lost.

Remove the service: `Remove-WebApplication -Site qrhtml -Name d; Remove-WebAppPool qrhtml-designs`.
