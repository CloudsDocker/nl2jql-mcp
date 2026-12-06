"""nl2jql — compile English into JQL without losing the question.

    >>> from nl2jql import compile_jql
    >>> compile_jql("list jiras assigned from Jenny").jql
    'assignee = currentUser() AND reporter = "Jenny"'
"""

from .api import CompileResult, compile_jql
from .compile import to_jql, validate
from .explain import explain
from .extract import extract
from .people import resolve
from .slots import Person, Role, Slots, StatusClass

__version__ = "0.1.0"

__all__ = [
    "CompileResult",
    "Person",
    "Role",
    "Slots",
    "StatusClass",
    "__version__",
    "compile_jql",
    "explain",
    "extract",
    "resolve",
    "to_jql",
    "validate",
]
