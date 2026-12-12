# anki-addon-pack

Anki add-on to share a set of installed AnkiWeb add-ons as a short code,
and install that set on another PC from the code.

[Available on AnkiWeb](https://ankiweb.net/shared/info/1230544883).

Tools > Addon Pack:
- Share Installed Add-ons - sends your selected installed add-ons to the
  backend, which creates a pack and returns a short code (copied to the
  clipboard)
- Install from Pack Code - fetches a pack by its code from the backend
  and installs its add-ons

`backend/` is a Cloudflare Worker + D1 API the "Install from Pack Code"
flow talks to. Packs are immutable - creating one always returns a new
code, there's no edit/delete.
