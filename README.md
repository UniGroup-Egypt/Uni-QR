# qrhtml

| URL | What it is | Source |
|---|---|---|
| https://qr.amrtop.online/ | QRCard Pro, the card maker | `index.html` |
| https://qr.amrtop.online/iqibla/ | iQIBLA Egypt links page | `iqibla/` |
| https://qr.amrtop.online/d/ | Studio: upload a Python design script, get a page and its QR | [`services/designs/`](services/designs/README.md) |

The iQIBLA QR code (`iqibla/assets/iqibla-qr.png` and `.svg`) opens `/iqibla/?s=qr`.

`iqibla-qr-unigroup.png` / `.svg` open `https://qr.unigroup.eg/iqibla/?s=qr`, the company address. `unigroup.eg`
is in a different Cloudflare account, so that address needs setup there first. Print it only once it opens, then
point `canonical` and the `og:` tags at it. The page opened on
`qr.unigroup.eg` already shows and downloads the company code.

The WhatsApp number on the page is the one listed on https://eg.iqibla.com/.

To host the page in the company's Cloudflare account: `python3 tools/make_company_site.py`, then in that account
Workers & Pages > Create application > Drag and drop `dist/qr-unigroup-site.zip`, then add the custom domain
`qr.unigroup.eg` to the new Pages project. The zip also forwards `/d/<name>/` to the studio server
(`tools/company_worker.js`), so designs published later open on the company address without another upload, and the
studio then puts that address in new QR codes. This has tests, but has not yet run in the company account.

**Printed codes are permanent.** Keep that address alive once the code is in print.

## Change the iQIBLA page

1. Edit the links in `iqibla/index.html` and `EXPECTED_LINKS` in `tests/test_iqibla.py`.
2. Only if the address changes: edit `URL` in `tools/make_qr.py`, then run `python3 tools/make_qr.py`.
3. Test, commit, push, publish.

The code points at the page, not at the four accounts, so changing a link does not need a new QR.

## Test

```bash
pip install -r requirements-dev.txt && playwright install chromium
python3 -m unittest discover tests      # local, no network (the forwarder test needs node)
python3 tests/eval_live.py              # the live site in a phone-sized browser
```

## Publish (on the server)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File E:\Projects\qrhtml\repo\deploy\deploy.ps1
```

IIS serves `E:\Projects\qrhtml\www` on `127.0.0.1:3020` (`deploy/setup-iis.ps1`), and a Cloudflare Tunnel
publishes it. Nothing needs a restart after publishing.

Cloudflare side (zone `amrtop.online`): a tunnel ingress rule `qr.amrtop.online -> http://127.0.0.1:3020` and a
proxied CNAME `qr` to the same tunnel. To take the site down, remove those two, then run
`Remove-Website qrhtml; Remove-WebAppPool qrhtml` on the server.

Scans can be counted in the IIS log of the `qrhtml` site: requests for `/iqibla/` with query `s=qr`.

## Note on the login

The card maker's login runs in the browser. It hides the editor, it does not protect anything.
