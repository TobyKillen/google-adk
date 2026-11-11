"""CLI wrapper for the tested ADK Web compatibility patch."""

# ruff: noqa: E402, I001

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from a2ui_agent.adk_web_patch import main  # noqa: E402
from a2ui_agent.logging_config import get_logger  # noqa: E402

logger = get_logger(__name__)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        logger.warning("ADK Web patch installation was interrupted")
        raise SystemExit(130) from None
