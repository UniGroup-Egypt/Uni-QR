# Upload service contract

Base path: `/d/` (an IIS application). Published pages are public; everything that changes something needs the login.

## Pages

| Route | Login | What |
|---|---|---|
| `GET /` | no (the page asks) | the studio |
| `GET /_/studio.js`, `studio.css`, `worker.js`, `design_runner.py`, `examples/iqibla.py` | no | studio assets |
| `GET /_/preview/{id}/{path}` | no, the 128-bit id is the key | a draft, kept up to 24 h |
| `GET /{slug}/{path}` | no | a published design (`/{slug}` redirects to `/{slug}/`) |

## API (`/_/api`)

| Call | Login | Body | Answer |
|---|---|---|---|
| `GET ping` | no | | `{service, instance}`, readable from any origin |
| `GET me` | no | | `{user or null, instance, companyUrl}` |
| `POST login` | no | `{user, password}` | cookie; 401 wrong, 429 after 8 tries in 15 min |
| `POST logout` | no | | |
| `POST password` | yes | `{current, next}` | new cookie, all other sessions end |
| `GET designs` | yes | | `[{slug, title, script, updated}]` |
| `POST drafts` | yes | `{script, inputs, files, title}` | `{id, preview}`; 400 bad file, 413 over 10 MB |
| `POST publish` | yes | `{draft, slug, replace}` | `{slug, replaced}`; 409 `exists`, 404 preview expired |
| `DELETE designs/{slug}` | yes | | 404 unknown |
| `GET designs/{slug}/script` | yes | | the script |

`script`, `inputs[]`, `files[]` are `{name, data}` with base64 data. Every write needs the header `X-Studio: 1`
and, when an `Origin` is sent, the same host. Errors are `{error}`.

## Commands (in the app folder, for administrators)

| Command | Exit |
|---|---|
| `dotnet Designs.dll set-password <user>` (password on stdin, 10 to 200 characters) | 0, or 2 too short |
| `dotnet Designs.dll publish <request.json> <slug> [--replace]` (request = the `drafts` body) | 0, 3 exists, 1 error |

## Data folder

```
auth.json                      one account, PBKDF2-SHA256 (600000)
instance.txt, keys/            installation id, cookie keys (DPAPI, this machine only)
designs/<slug>/design.json     current version and the last 10
designs/<slug>/<version>/      site/ (served) and source/ (script and its inputs), never changed
drafts/<id>/                   previews
studio.log                     time, visitor, action
```

## Security rules that must hold

1. No uploaded Python runs on the server.
2. The script runs in a worker whose CSP only reaches `cdn.jsdelivr.net`.
3. Published and preview HTML/SVG get `Content-Security-Policy: sandbox` without `allow-same-origin`.

## Company address

`tools/company_worker.js` forwards only `GET`/`HEAD` of `/d/<slug>/...` and `/d/_/api/ping` to this service.
