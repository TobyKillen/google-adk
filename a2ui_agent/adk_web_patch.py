"""Install the temporary A2UI action bridge into ADK Web 2.14."""

from __future__ import annotations

import re
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Final

from pydantic import BaseModel

from a2ui_agent.logging_config import configure_logging, get_logger

logger = get_logger(__name__)

EXPECTED_ADK_VERSION: Final[str] = "2.14.0"
PATCH_MARKER: Final[str] = "A2UI_WEB_ACTION_BRIDGE_V2"
OLD_PATCH_MARKER: Final[str] = "A2UI_WEB_ACTION_BRIDGE_V1"
CHAT_CONSTRUCTOR: Final[str] = (
    "constructor(){Ir(()=>{this.themeService?.currentTheme()&&"
    "this.updateRenderedGraph()})}ngOnInit(){"
)
PATCHED_CHAT_CONSTRUCTOR: Final[str] = (
    "constructor(){/* A2UI_WEB_ACTION_BRIDGE_V2 */"
    "this.a2uiActionHandler=e=>{const a=e.detail;"
    "if(!a)return;"
    "this.sendMessage({role:'user',parts:[{text:'A2UI userAction: '+"
    "JSON.stringify(a)}]});"
    "};window.addEventListener('adk-a2ui-action',this.a2uiActionHandler);"
    "Ir(()=>{this.themeService?.currentTheme()&&this.updateRenderedGraph()})}ngOnInit(){"
)
CHAT_CONSTRUCTOR_V1: Final[str] = (
    "constructor(){/* A2UI_WEB_ACTION_BRIDGE_V1 */"
    "this.a2uiActionSubscription=C(W5).events.subscribe(({message:e,completion:i})=>{"
    "const a=e?.userAction;"
    "if(!a){i?.next({status:'ignored'});return}"
    "this.sendMessage({role:'user',parts:[{text:'A2UI userAction: '+"
    "JSON.stringify(a)}]});"
    "i?.next({status:'sent'})"
    "});"
    "Ir(()=>{this.themeService?.currentTheme()&&this.updateRenderedGraph()})}ngOnInit(){"
)
CHAT_DESTROY: Final[str] = (
    "ngOnDestroy(){this.handleStopMessage(),this.streamChatService.closeStream()}"
)
PATCHED_CHAT_DESTROY: Final[str] = (
    "ngOnDestroy(){window.removeEventListener('adk-a2ui-action',this.a2uiActionHandler),"
    "this.handleStopMessage(),this.streamChatService.closeStream()}"
)
CHAT_DESTROY_V1: Final[str] = (
    "ngOnDestroy(){this.a2uiActionSubscription?.unsubscribe(),"
    "this.handleStopMessage(),this.streamChatService.closeStream()}"
)
ACTION_DISPATCH: Final[str] = (
    "let a={userAction:{name:e.name,sourceComponentId:i.id,surfaceId:r,"
    "timestamp:new Date().toISOString(),context:o}};return this.processor.dispatch(a)"
)
PATCHED_ACTION_DISPATCH: Final[str] = (
    "let a={userAction:{name:e.name,sourceComponentId:i.id,surfaceId:r,"
    "timestamp:new Date().toISOString(),context:o}};"
    "window.dispatchEvent(new CustomEvent('adk-a2ui-action',{detail:a.userAction}));"
    "return this.processor.dispatch(a)"
)


class PatchError(RuntimeError):
    """Raised when installed ADK Web assets do not match the expected build."""


class AdkWebAssets(BaseModel):
    """Resolved paths for the installed ADK Web browser assets."""

    browser_directory: Path
    bundle: Path
    index: Path


class PatchResult(BaseModel):
    """Outcome of installing the ADK Web action bridge."""

    bundle: Path
    bundle_changed: bool
    index_changed: bool


def patch_bundle_source(source: str) -> tuple[str, bool]:
    """Return patched bundle source and whether it changed."""

    if PATCH_MARKER in source:
        return source, False

    updated = source
    if OLD_PATCH_MARKER in updated:
        has_single_v1_constructor = updated.count(CHAT_CONSTRUCTOR_V1) == 1
        has_single_v1_destroy = updated.count(CHAT_DESTROY_V1) == 1
        if not (has_single_v1_constructor and has_single_v1_destroy):
            raise PatchError("Found an incomplete v1 bridge; no files were changed.")
        updated = updated.replace(CHAT_CONSTRUCTOR_V1, PATCHED_CHAT_CONSTRUCTOR, 1)
        updated = updated.replace(CHAT_DESTROY_V1, PATCHED_CHAT_DESTROY, 1)
    else:
        for target, label in (
            (CHAT_CONSTRUCTOR, "chat constructor"),
            (CHAT_DESTROY, "chat teardown"),
        ):
            if updated.count(target) != 1:
                raise PatchError(
                    f"Could not locate the expected ADK Web {label}. "
                    "No files were changed."
                )
        updated = updated.replace(CHAT_CONSTRUCTOR, PATCHED_CHAT_CONSTRUCTOR, 1)
        updated = updated.replace(CHAT_DESTROY, PATCHED_CHAT_DESTROY, 1)

    if updated.count(ACTION_DISPATCH) != 1:
        raise PatchError(
            "Could not locate the expected ADK Web A2UI action dispatcher. "
            "No files were changed."
        )
    updated = updated.replace(ACTION_DISPATCH, PATCHED_ACTION_DISPATCH, 1)
    return updated, True


def patch_index_html(html: str, bundle_name: str) -> tuple[str, bool]:
    """Add the bridge cache key to the ADK Web entry script."""

    cache_busted_tag = f'src="./{bundle_name}?a2ui_action_bridge=2" type="module"'
    script_pattern = re.compile(
        rf'src="\./{re.escape(bundle_name)}(?:\?[^\"]*)?" type="module"'
    )
    if len(script_pattern.findall(html)) != 1:
        raise PatchError("Could not locate the ADK Web entry script in index.html.")
    updated = script_pattern.sub(cache_busted_tag, html, count=1)
    return updated, updated != html


def locate_adk_web_assets() -> AdkWebAssets:
    """Find and validate the installed ADK Web bundle and index paths."""

    import google.adk.cli

    browser_directory = Path(google.adk.cli.__file__).parent / "browser"
    bundles = list(browser_directory.glob("main-*.js"))
    if len(bundles) != 1:
        raise PatchError(
            f"Expected one ADK Web main bundle in {browser_directory}; "
            f"found {len(bundles)}."
        )
    index = browser_directory / "index.html"
    if not index.is_file():
        raise PatchError(f"ADK Web index was not found at {index}.")
    return AdkWebAssets(
        browser_directory=browser_directory,
        bundle=bundles[0],
        index=index,
    )


def install_action_bridge() -> PatchResult:
    """Install the action bridge in the supported ADK Web distribution."""

    adk_version = version("google-adk")
    if adk_version != EXPECTED_ADK_VERSION:
        raise PatchError(
            f"This patch targets google-adk {EXPECTED_ADK_VERSION}; found "
            f"{adk_version}. Review the ADK Web bundle before adapting the patch."
        )

    assets = locate_adk_web_assets()
    bundle_source, bundle_changed = patch_bundle_source(
        assets.bundle.read_text(encoding="utf-8")
    )
    index_html, index_changed = patch_index_html(
        assets.index.read_text(encoding="utf-8"), assets.bundle.name
    )
    if bundle_changed:
        assets.bundle.write_text(bundle_source, encoding="utf-8")
    if index_changed:
        assets.index.write_text(index_html, encoding="utf-8")
    result = PatchResult(
        bundle=assets.bundle,
        bundle_changed=bundle_changed,
        index_changed=index_changed,
    )
    logger.info(
        "ADK Web bridge installation completed: bundle_changed=%s index_changed=%s",
        bundle_changed,
        index_changed,
    )
    return result


def main() -> int:
    """Install the action bridge and return a process exit code."""

    configure_logging()
    try:
        result = install_action_bridge()
    except (ImportError, OSError, PackageNotFoundError, PatchError) as error:
        logger.error("Could not install ADK Web action bridge: %s", error)
        print(str(error), file=sys.stderr)
        return 2
    print(
        f"A2UI action bridge is installed for ADK Web "
        f"{EXPECTED_ADK_VERSION} in {result.bundle}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
