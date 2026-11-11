"""Tests for the pure ADK Web bundle patch transformations."""

from pathlib import Path

import pytest

import a2ui_agent.adk_web_patch as patch_module
from a2ui_agent.adk_web_patch import (
    ACTION_DISPATCH,
    CHAT_CONSTRUCTOR,
    CHAT_CONSTRUCTOR_V1,
    CHAT_DESTROY,
    CHAT_DESTROY_V1,
    PATCH_MARKER,
    AdkWebAssets,
    PatchError,
    install_action_bridge,
    patch_bundle_source,
    patch_index_html,
)


def unpatched_bundle() -> str:
    """Return the minimal source fragments required by the bridge patch."""

    return "\n".join((CHAT_CONSTRUCTOR, CHAT_DESTROY, ACTION_DISPATCH))


def test_patch_bundle_source_is_idempotent() -> None:
    """Applying the bridge twice changes the bundle only once."""

    patched, changed = patch_bundle_source(unpatched_bundle())
    second, changed_again = patch_bundle_source(patched)

    assert changed is True
    assert PATCH_MARKER in patched
    assert changed_again is False
    assert second == patched


def test_patch_bundle_rejects_unknown_build() -> None:
    """An unexpected minified bundle is never modified speculatively."""

    with pytest.raises(PatchError, match="chat constructor"):
        patch_bundle_source("unknown bundle")


def test_patch_bundle_rejects_incomplete_previous_bridge() -> None:
    """A partially installed older bridge is rejected safely."""

    with pytest.raises(PatchError, match="incomplete v1 bridge"):
        patch_bundle_source(CHAT_CONSTRUCTOR_V1 + ACTION_DISPATCH)


def test_patch_bundle_upgrades_previous_bridge() -> None:
    """The known v1 bridge is replaced by the current implementation."""

    source = "\n".join((CHAT_CONSTRUCTOR_V1, CHAT_DESTROY_V1, ACTION_DISPATCH))

    patched, changed = patch_bundle_source(source)

    assert changed is True
    assert PATCH_MARKER in patched
    assert "A2UI_WEB_ACTION_BRIDGE_V1" not in patched


def test_patch_index_adds_and_reuses_cache_key() -> None:
    """The index transformation adds one stable browser cache key."""

    html = '<script src="./main-ABC.js" type="module"></script>'

    patched, changed = patch_index_html(html, "main-ABC.js")
    second, changed_again = patch_index_html(patched, "main-ABC.js")

    assert changed is True
    assert "?a2ui_action_bridge=2" in patched
    assert changed_again is False
    assert second == patched


def test_patch_index_rejects_unknown_entry_script() -> None:
    """An index without the expected bundle is rejected."""

    with pytest.raises(PatchError, match="entry script"):
        patch_index_html("<html></html>", "main-ABC.js")


def test_install_action_bridge_writes_validated_assets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The installer writes both validated transformations once."""

    bundle = tmp_path / "main-ABC.js"
    index = tmp_path / "index.html"
    bundle.write_text(unpatched_bundle(), encoding="utf-8")
    index.write_text(
        '<script src="./main-ABC.js" type="module"></script>', encoding="utf-8"
    )
    assets = AdkWebAssets(browser_directory=tmp_path, bundle=bundle, index=index)
    monkeypatch.setattr(patch_module, "version", lambda _: "2.14.0")
    monkeypatch.setattr(patch_module, "locate_adk_web_assets", lambda: assets)

    result = install_action_bridge()

    assert result.bundle_changed is True
    assert result.index_changed is True
    assert PATCH_MARKER in bundle.read_text(encoding="utf-8")
    assert "?a2ui_action_bridge=2" in index.read_text(encoding="utf-8")


def test_install_action_bridge_rejects_unsupported_adk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The installer is pinned to the browser build it understands."""

    monkeypatch.setattr(patch_module, "version", lambda _: "9.9.9")

    with pytest.raises(PatchError, match="targets google-adk"):
        install_action_bridge()


def test_main_reports_patch_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The CLI returns a useful non-zero result for an incompatible build."""

    def fail_install() -> None:
        """Raise the deterministic compatibility error used by this test."""

        raise PatchError("unsupported assets")

    monkeypatch.setattr(patch_module, "install_action_bridge", fail_install)

    assert patch_module.main() == 2
    assert "unsupported assets" in capsys.readouterr().err
