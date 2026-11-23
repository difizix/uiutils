"""Studio page: pick a file under a root by regex pattern, view and edit it; the caller injects the actions.

The page itself never writes an existing file: saving, running etc. are buttons the caller draws via
*toolbar(path, text)* (e.g. `save_button`), so an inspection-only page cannot modify files by accident.
"""

from collections.abc import Callable, Sequence
from pathlib import Path

import streamlit as st

from uiutils.file_discovery import walk_files
from uiutils.textfilter import filter_by_search_query

LANGS = {".py": "python", ".json": "json", ".md": "markdown", ".sh": "sh"}


def _editor(path: Path, text: str, key: str) -> str:
    """The edited text; `streamlit-code-editor` if installed, else a text area."""
    try:
        from code_editor import code_editor  # noqa: PLC0415 -- optional dependency
    except ImportError:
        return st.text_area(path.name, value=text, height=600, key=key, label_visibility="collapsed")
    resp = code_editor(text, lang=LANGS.get(path.suffix, "text"), theme="monokai", key=key,
                       options={"wrap": True}, response_mode=["debounce", "blur"])
    return resp.get("text") or text  # "" until the editor's first event


def render_studio(root: Path, patterns: Sequence[str], toolbar: Callable[[Path | None, str], None] | None = None,
                  template: str = "", key: str = "studio",
                  prune: Callable[[Path], bool] | None = None) -> tuple[Path | None, str]:
    """Pick a regex pattern (or type one) and a matching file under *root*, edit it; returns (path, edited text).

    A typed name matching the chosen pattern that does not exist yet can be created from *template*.
    *toolbar(path, text)* is drawn next to the selectors. The pattern and file are bound to the URL as
    `?<key>_pattern=...&<key>_file=...`, so *key* must be unique across pages.
    """
    pat_col, sel_col, tool_col = st.columns([2, 2, 3])
    pattern = pat_col.selectbox("Pattern", list(patterns), index=0 if patterns else None, key=f"{key}_pattern",
                                accept_new_options=True, placeholder="regex pattern...",
                                label_visibility="collapsed", bind="query-params") or ""
    if st.session_state.get(f"{key}_prev_pat", pattern) != pattern:
        st.session_state.pop(f"{key}_file", None)
    st.session_state[f"{key}_prev_pat"] = pattern

    all_files = sorted(str(p) for p in walk_files(root, prune))
    files, has_err = filter_by_search_query(all_files, pattern)
    rel = sel_col.selectbox("File", files, index=0 if files else None, key=f"{key}_file", accept_new_options=True,
                            placeholder=pattern or "file...", label_visibility="collapsed", bind="query-params")
    if has_err:
        st.error(f"Invalid regex pattern: `{pattern}`")
    path, text = None, ""
    if rel and not has_err:
        path = (root / rel).resolve()
        if not path.is_file():
            matched, _ = filter_by_search_query([rel], pattern)
            if not (pattern and matched) or not path.is_relative_to(root.resolve()):
                st.error(f"`{rel}` does not match `{pattern}`.")
                path = None
            elif st.button(f"🆕 Create `{rel}`", key=f"{key}_create"):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(template)
                st.rerun()
            else:
                path = None
    if path:
        text = _editor(path, path.read_text(), key=f"{key}_text_{rel}")
    elif not files and not has_err:
        st.info(f"No files match `{pattern}`; type a name to create one.")
    if toolbar:
        with tool_col:
            toolbar(path, text)
    return path, text


def save_button(path: Path | None, text: str, key: str = "studio_save") -> None:
    """💾 Save: writes *text* to *path*; disabled while they agree. For toolbars of render_studio."""
    changed = path is not None and text != path.read_text()
    if st.button("💾 Save", key=key, disabled=not changed, type="primary" if changed else "secondary"):
        path.write_text(text)
        st.toast(f"Saved {path.name}", icon="💾")
        st.rerun()
