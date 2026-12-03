"""Load built-in renderers and verify registry coverage."""

from ..registry import _RENDERERS, validate_renderers
from .chart import _render_chart
from .comparison import _render_comparison
from .conclusion import _render_conclusion
from .stat import _render_stat_highlight
from .table import _render_table
from .text import _render_bullets, _render_two_columns
from .title import _render_title

# Sources is an internal planned slide, not a selectable ARC-06 layout.
_RENDERERS["sources"] = _render_bullets
validate_renderers()
