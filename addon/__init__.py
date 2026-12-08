from aqt import mw
from aqt.addons import DownloadError, InstallError, download_addons
from aqt.qt import QAction, QInputDialog, qconnect
from aqt.utils import showInfo, showWarning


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


_action = QAction("Addon Pack: ID List Install", mw)
qconnect(_action.triggered, _install_from_pasted_ids)
mw.form.menuTools.addAction(_action)
