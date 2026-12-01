from typing import TYPE_CHECKING

from .base import Formatter
from .utils import FormatterType, get_formatter

if TYPE_CHECKING:
    from .rich_formatter import RichFormatter

    HAS_RICH: bool
else:
    try:
        from .rich_formatter import RichFormatter

        HAS_RICH = True
    except ImportError:
        RichFormatter = None
        HAS_RICH = False
