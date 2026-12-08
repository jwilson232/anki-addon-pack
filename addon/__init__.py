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
from aqt.utils import showInfo, showWarning, tooltip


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


def _installed_ankiweb_addons():
    addons = []
    for meta in mw.addonManager.all_addon_meta():
        if meta.dir_name.isdigit():
            addons.append((int(meta.dir_name), meta.human_name()))
    addons.sort(key=lambda pair: pair[1].lower())
    return addons


def _copy_installed_ids():
    addons = _installed_ankiweb_addons()
    if not addons:
        showInfo("No AnkiWeb add-ons installed.")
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
        checkboxes.append((checkbox, id_))

    def _set_all(checked):
        for checkbox, _id in checkboxes:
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

    selected_ids = [id_ for checkbox, id_ in checkboxes if checkbox.isChecked()]
    if not selected_ids:
        showInfo("Nothing selected.")
        return

    mw.app.clipboard().setText(", ".join(str(id_) for id_ in selected_ids))
    tooltip(f"Copied {len(selected_ids)} add on id(s) to clipboard.")


_menu = QMenu("Addon Pack", mw)
mw.form.menuTools.addMenu(_menu)

_copy_action = QAction("Copy Installed IDs", mw)
qconnect(_copy_action.triggered, _copy_installed_ids)
_menu.addAction(_copy_action)

_install_action = QAction("Install from IDs", mw)
qconnect(_install_action.triggered, _install_from_pasted_ids)
_menu.addAction(_install_action)
