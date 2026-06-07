"""Streamlit app for renaming Revit family (.rfa) files."""

from __future__ import annotations

import streamlit as st

from claude_client import get_api_key, test_connection, validate_renames
from renamer import (
    RenameStatus,
    apply_renames,
    build_rename_plan,
    get_renames_to_apply,
    has_blocking_issues,
)

st.set_page_config(page_title="Revit Family Renamer", page_icon="📁", layout="wide")

STATUS_LABELS = {
    RenameStatus.UNCHANGED: "unchanged",
    RenameStatus.WILL_RENAME: "will rename",
    RenameStatus.COLLISION: "collision",
    RenameStatus.TARGET_EXISTS: "target exists",
}


def _init_session_state() -> None:
    defaults = {
        "entries": None,
        "folder_path": "",
        "validation": None,
        "apply_results": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _status_display(status: RenameStatus) -> str:
    return STATUS_LABELS.get(status, str(status))


_init_session_state()

st.title("Revit Family Renamer")
st.caption(
    "Rename `.rfa` files by replacing spaces, dashes, and hyphens with underscores."
)

with st.sidebar:
    st.header("Claude API")
    api_key = get_api_key()
    if api_key:
        st.success("API key loaded")
    else:
        st.error("API key missing")
        st.info("Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`.")

    if st.button("Test Claude connection", use_container_width=True):
        try:
            reply = test_connection()
            st.success(f"Connected. Claude replied: {reply.strip()}")
        except Exception as exc:
            st.error(f"Connection failed: {exc}")

folder_path = st.text_input(
    "Folder path",
    value=st.session_state.folder_path,
    placeholder=r"C:\Families\Doors",
    help="Path to the folder containing Revit family (.rfa) files.",
)
include_subfolders = st.checkbox("Include subfolders", value=False)

col_scan, _ = st.columns([1, 4])
with col_scan:
    scan_clicked = st.button("Scan folder", type="primary", use_container_width=True)

if scan_clicked:
    st.session_state.folder_path = folder_path
    st.session_state.validation = None
    st.session_state.apply_results = None

    if not folder_path.strip():
        st.error("Please enter a folder path.")
    else:
        try:
            entries = build_rename_plan(
                folder_path.strip(),
                include_subfolders=include_subfolders,
            )
            st.session_state.entries = entries
            if not entries:
                st.warning("No `.rfa` files found in that folder.")
            else:
                st.success(f"Found {len(entries)} `.rfa` file(s).")
        except NotADirectoryError:
            st.session_state.entries = None
            st.error(f"Folder not found or not a directory: {folder_path}")
        except Exception as exc:
            st.session_state.entries = None
            st.error(f"Scan failed: {exc}")

entries = st.session_state.entries

if entries is not None and len(entries) > 0:
    st.subheader("Rename preview")
    preview_rows = [
        {
            "Original name": e.original_name,
            "Proposed name": e.proposed_name,
            "Status": _status_display(e.status),
        }
        for e in entries
    ]
    st.dataframe(preview_rows, use_container_width=True, hide_index=True)

    rename_count = len(get_renames_to_apply(entries))
    unchanged_count = sum(1 for e in entries if e.status == RenameStatus.UNCHANGED)
    st.write(
        f"**{rename_count}** file(s) will be renamed, "
        f"**{unchanged_count}** already match the naming rule."
    )

    if has_blocking_issues(entries):
        st.error(
            "Collisions or target conflicts detected. Resolve these before applying renames."
        )

    st.subheader("Claude validation")
    if st.button("Validate with Claude", use_container_width=False):
        if not api_key:
            st.error("Set `ANTHROPIC_API_KEY` in your `.env` file before validating.")
        else:
            with st.spinner("Asking Claude to review proposed renames..."):
                try:
                    st.session_state.validation = validate_renames(entries)
                except Exception as exc:
                    st.session_state.validation = None
                    st.error(f"Claude validation failed: {exc}")

    validation = st.session_state.validation
    if validation is not None:
        st.write("**Summary**")
        st.info(validation.summary)

        if validation.collisions:
            st.write("**Collisions**")
            for item in validation.collisions:
                st.warning(item)

        if validation.warnings:
            st.write("**Warnings**")
            for item in validation.warnings:
                st.warning(item)

        if validation.raw_response:
            with st.expander("Raw Claude response"):
                st.text(validation.raw_response)

        if validation.safe_to_apply:
            st.success("Claude: safe to apply")
        else:
            st.error("Claude: not safe to apply")

    st.subheader("Apply renames")
    local_blocked = has_blocking_issues(entries)
    claude_blocked = validation is not None and not validation.safe_to_apply
    no_renames = rename_count == 0

    confirmed = st.checkbox(
        "I have reviewed the preview and want to rename files in place.",
        disabled=no_renames or local_blocked,
    )

    apply_disabled = (
        no_renames
        or local_blocked
        or claude_blocked
        or not confirmed
        or validation is None
    )

    if validation is None and not no_renames and not local_blocked:
        st.caption("Run Claude validation before applying renames.")

    if st.button("Apply renames", type="primary", disabled=apply_disabled):
        results = apply_renames(entries)
        st.session_state.apply_results = results

        failed = [r for r in results if r.status == "failed"]
        if failed:
            st.error(f"Rename stopped at: {failed[0].original_name}")
            st.error(failed[0].error)
        else:
            st.success(f"Renamed {len(results)} file(s) successfully.")

        try:
            st.session_state.entries = build_rename_plan(
                st.session_state.folder_path,
                include_subfolders=include_subfolders,
            )
            st.session_state.validation = None
        except Exception:
            pass

    apply_results = st.session_state.apply_results
    if apply_results:
        st.write("**Apply results**")
        st.dataframe(
            [
                {
                    "Original name": r.original_name,
                    "New name": r.new_name,
                    "Status": r.status,
                    "Error": r.error or "",
                }
                for r in apply_results
            ],
            use_container_width=True,
            hide_index=True,
        )
