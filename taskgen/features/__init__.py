"""Built-in feature catalog for pallets/click.

Each entry is a complete, hand-designed feature blueprint (spec, reference
solution, independent second solution, mutants, hidden tests). The five
entries deliberately differ in *kind* - dispatch, interaction rule,
validation rule, new type parameter, limit rule - so the generated tasks
vary in behaviour, not just wording.
"""

from taskgen.features.command_aliases import FEATURE as COMMAND_ALIASES
from taskgen.features.intrange_step import FEATURE as INTRANGE_STEP
from taskgen.features.option_conflicts import FEATURE as OPTION_CONFLICTS
from taskgen.features.option_max_count import FEATURE as OPTION_MAX_COUNT
from taskgen.features.path_extensions import FEATURE as PATH_EXTENSIONS

CATALOG = [
    COMMAND_ALIASES,
    OPTION_CONFLICTS,
    INTRANGE_STEP,
    PATH_EXTENSIONS,
    OPTION_MAX_COUNT,
]

__all__ = ["CATALOG"]
