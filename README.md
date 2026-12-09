# anki-addon-pack

Anki add-on to share a set of installed AnkiWeb add-ons as a short code,
and install that set on another PC from the code.

Tools > Addon Pack:
- Copy Installed IDs - copies your installed add-ons' AnkiWeb ids to the
  clipboard
- Install from IDs - installs add-ons from a pasted list of ids
- Install from Pack Code - fetches a pack by its code from the backend
  and installs its add-ons

`backend/` is a Cloudflare Worker + D1 API the "Install from Pack Code"
flow talks to. Packs are immutable - creating one always returns a new
code, there's no edit/delete.
