import base64
import html
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone

from aqt import mw
from aqt.addons import DownloadError, InstallError, download_addons
from aqt.qt import (
    QAction,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QInputDialog,
    QMenu,
    QVBoxLayout,
    qconnect,
)
from aqt.utils import askUser, showInfo, showText, showWarning

_ENV_PATH = os.path.join(os.path.dirname(__file__), ".env")
_HISTORY_PATH = os.path.join(os.path.dirname(__file__), "pack_history.json")


def _load_history():
    try:
        with open(_HISTORY_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return []


def _record_history(code, pack_name, action):
    history = _load_history()
    history.append(
        {
            "code": code,
            "pack_name": pack_name,
            "action": action,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
    with open(_HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)


def _read_env():
    env = {}
    try:
        with open(_ENV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                env[key.strip()] = value.strip()
    except OSError:
        pass
    return env


def _backend_url():
    # Stored base64-encoded, not as a plain URL - not a real secret, just
    # avoids it being glanceable/grep-able if someone opens .env directly.
    encoded = _read_env().get("BACKEND_URL_B64", "").strip()
    if not encoded:
        return ""
    try:
        return base64.b64decode(encoded).decode("utf-8").strip().rstrip("/")
    except (ValueError, UnicodeDecodeError):
        return ""


def _website_url():
    return _read_env().get("WEBSITE_URL", "").strip().rstrip("/")


def _parse_ids(text):
    ids = []
    for token in text.replace(",", " ").split():
        if not token.isdigit():
            raise ValueError(f"not a valid id: {token!r}")
        ids.append(int(token))
    return ids


def _on_done(log):
    installed = []
    failed = []
    for id_, result in log:
        if isinstance(result, DownloadError):
            failed.append(f"{id_} (download failed: {result.status_code or result.exception})")
        elif isinstance(result, InstallError):
            failed.append(f"{id_} (install failed: {result.errmsg})")
        else:
            installed.append(result.name)

    lines = []
    if installed:
        lines.append("Installed:")
        lines.extend(f"- {name}" for name in installed)
    if failed:
        lines.append("Failed:")
        lines.extend(f"- {entry}" for entry in failed)
    if installed:
        lines.append("\nDownload complete. Please restart Anki to apply changes.")

    showInfo("\n".join(lines))


def _install_from_pasted_ids():
    text, ok = QInputDialog.getMultiLineText(
        mw, "Addon Pack", "AnkiWeb add-on ids (space or comma separated):"
    )
    if not ok or not text.strip():
        return

    try:
        ids = _parse_ids(text)
    except ValueError as exc:
        showWarning(str(exc))
        return

    download_addons(parent=mw, mgr=mw.addonManager, ids=ids, on_done=_on_done)


def _fetch_pack(code, backend_url):
    # Cloudflare's edge security blocks the default Python-urllib User-Agent
    # outright (403, error 1010) before the request reaches the Worker.
    req = urllib.request.Request(
        f"{backend_url}/packs/{code}",
        headers={"User-Agent": "anki-addon-pack"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def _create_pack(pack_name, addons, backend_url):
    req = urllib.request.Request(
        f"{backend_url}/packs",
        data=json.dumps({"pack_name": pack_name, "addons": addons}).encode("utf-8"),
        headers={
            "User-Agent": "anki-addon-pack",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def _confirm_and_install_pack(pack):
    addons = pack.get("addons") or []
    if not addons:
        showWarning("This pack contains no add-ons.")
        return

    names = "\n".join(f"- {addon['name']} ({addon['id']})" for addon in addons)
    message = f"Install pack \"{pack.get('pack_name', '')}\"?\n\nThis will install:\n{names}"
    if not askUser(message, parent=mw, title="Addon Pack"):
        return

    _record_history(pack.get("code", ""), pack.get("pack_name", ""), "installed")
    ids = [addon["id"] for addon in addons]
    download_addons(parent=mw, mgr=mw.addonManager, ids=ids, on_done=_on_done)


def _install_from_remote_code():
    backend_url = _backend_url()
    if not backend_url:
        showWarning("No backend URL configured (.env is missing BACKEND_URL).")
        return

    code, ok = QInputDialog.getText(mw, "Addon Pack", "Pack code:")
    if not ok or not code.strip():
        return
    code = code.strip()

    def on_fetched(future):
        try:
            pack = future.result()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                showWarning(f"No pack found for code {code!r}.")
            else:
                showWarning(f"Failed to fetch pack: {exc}")
            return
        except Exception as exc:
            showWarning(f"Failed to fetch pack: {exc}")
            return

        _confirm_and_install_pack(pack)

    mw.taskman.run_in_background(lambda: _fetch_pack(code, backend_url), on_fetched)


def _installed_ankiweb_addons():
    addons = []
    for meta in mw.addonManager.all_addon_meta():
        if meta.dir_name.isdigit():
            addons.append((int(meta.dir_name), meta.human_name()))
    addons.sort(key=lambda pair: pair[1].lower())
    return addons


def _share_installed_addons():
    addons = _installed_ankiweb_addons()
    if not addons:
        showInfo("No AnkiWeb add-ons installed.")
        return

    backend_url = _backend_url()
    if not backend_url:
        showWarning("No backend URL configured (.env is missing BACKEND_URL).")
        return

    dialog = QDialog(mw)
    dialog.setWindowTitle("Addon Pack")
    layout = QVBoxLayout(dialog)

    select_all = QCheckBox("Select all")
    select_all.setChecked(True)
    layout.addWidget(select_all)

    checkboxes = []
    for id_, name in addons:
        checkbox = QCheckBox(f"{name} ({id_})")
        checkbox.setChecked(True)
        layout.addWidget(checkbox)
        checkboxes.append((checkbox, id_, name))

    def _set_all(checked):
        for checkbox, _id, _name in checkboxes:
            checkbox.setChecked(checked)

    qconnect(select_all.toggled, _set_all)

    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    qconnect(buttons.accepted, dialog.accept)
    qconnect(buttons.rejected, dialog.reject)
    layout.addWidget(buttons)

    if not dialog.exec():
        return

    selected = [
        {"id": id_, "name": name}
        for checkbox, id_, name in checkboxes
        if checkbox.isChecked()
    ]
    if not selected:
        showInfo("Nothing selected.")
        return

    pack_name, ok = QInputDialog.getText(mw, "Addon Pack", "Pack name:")
    if not ok or not pack_name.strip():
        return
    pack_name = pack_name.strip()

    def on_created(future):
        try:
            pack = future.result()
        except Exception as exc:
            showWarning(f"Failed to create pack: {exc}")
            return

        code = pack.get("code", "")
        _record_history(code, pack.get("pack_name", pack_name), "created")
        mw.app.clipboard().setText(code)
        showInfo(f"Pack created: {code}\n\n(copied to clipboard)")

    mw.taskman.run_in_background(
        lambda: _create_pack(pack_name, selected, backend_url), on_created
    )


def _show_history():
    history = _load_history()
    if not history:
        showInfo("No pack history yet.")
        return

    website_url = _website_url()
    rows = []
    for entry in reversed(history):
        when = entry.get("timestamp", "")[:10]
        action = html.escape(entry.get("action", "?"))
        code = entry.get("code", "")
        name = html.escape(entry.get("pack_name", ""))
        if website_url and code:
            code_html = f'<a href="{website_url}?code={html.escape(code)}">{html.escape(code)}</a>'
        else:
            code_html = html.escape(code)
        rows.append(f"<tr><td>{when}</td><td>{action}</td><td>{code_html}</td><td>{name}</td></tr>")

    body = "<table cellspacing=6>" + "".join(rows) + "</table>"
    showText(body, type="html", title="Addon Pack: History")


_menu = QMenu("Addon Pack", mw)
mw.form.menuTools.addMenu(_menu)

_share_action = QAction("Share Installed Add-ons", mw)
qconnect(_share_action.triggered, _share_installed_addons)
_menu.addAction(_share_action)

_install_action = QAction("Install from IDs", mw)
qconnect(_install_action.triggered, _install_from_pasted_ids)
_menu.addAction(_install_action)

_install_code_action = QAction("Install from Pack Code", mw)
qconnect(_install_code_action.triggered, _install_from_remote_code)
_menu.addAction(_install_code_action)

_history_action = QAction("View Pack History", mw)
qconnect(_history_action.triggered, _show_history)
_menu.addAction(_history_action)
