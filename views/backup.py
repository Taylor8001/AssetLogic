"""Local, whole-database transfer for the IT view."""

import sqlite3
from datetime import datetime

import streamlit as st

from storage import Storage


def _restore(store, content, preview, confirmation):
    """Restore the confirmed preview and show the recovery path on the next rerun."""
    if not st.session_state.get(confirmation):
        return
    try:
        recovery = store.restore_backup(content, preview)
    except ValueError as error:
        st.error(f"Nothing was restored. {error}")
    except (OSError, sqlite3.Error):
        st.error("Restore failed. Your records are unchanged. Check the file and available disk space.")
    else:
        st.session_state.clear()
        st.session_state.recovery_path = str(recovery)


def backup_panel(store: Storage):
    """Offer a SQLite snapshot for download and preview a whole-database restore."""
    st.header("Backup & restore", icon=":material/backup:")
    st.write("Move all saved AssetLogic records to another installation or return to a previous backup.")
    st.caption("This file contains both IT and Finance history. Keep it private. "
               "Each installation works independently after a transfer.")
    try:
        content = store.create_backup()
    except (ValueError, OSError, sqlite3.Error):
        st.error("Could not verify a backup. Check the database and available disk space.")
        return
    with st.container(border=True, horizontal=True, vertical_alignment="center"):
        with st.container(gap="xsmall"):
            st.subheader("Save a backup")
            st.caption("Use Refresh before downloading to include the latest saved changes.")
        st.download_button("Download backup", content, icon=":material/download:",
                           file_name=datetime.now().strftime("AssetLogic-%Y%m%d-%H%M%S.sqlite3"),
                           mime="application/vnd.sqlite3", on_click="ignore")
    with st.container(border=True):
        _restore_panel(store, content)


def _restore_panel(store: Storage, content: bytes):
    """Preview the upload against the same snapshot offered for download."""
    st.subheader("Restore from a backup")
    upload = st.file_uploader("Choose a trusted backup from this version of AssetLogic",
                              type=["sqlite3"], key="backup_upload")
    if upload is None:
        return
    data = upload.getvalue()
    try:
        preview = store.preview_backup(data, current=content)
    except ValueError as error:
        st.error(str(error))
        return
    except (OSError, sqlite3.Error):
        st.error("Unable to read this backup. Check the file and available disk space.")
        return
    st.write(f"**Backup contents** · {preview.items} items · {preview.reviews} IT reviews · "
             f"{preview.revisions} plan snapshots")
    st.warning("Restoring replaces all local records, including demo data. "
               "AssetLogic saves a recovery copy first. Records will not be merged.")
    st.caption(f"Destination: {store.path}")
    st.caption(f"Recovery folder: {store.path.parent / 'backups'}")
    # Changing the upload or the local records invalidates earlier consent.
    confirmation = f"confirm_{preview.incoming_hash}_{preview.current_hash}"
    confirmed = st.checkbox("I want to replace all current records with this backup.", key=confirmation)
    st.button("Restore backup", key="restore_backup", type="primary", icon=":material/restore:",
              disabled=not confirmed,
              on_click=_restore, args=(store, data, preview, confirmation))
