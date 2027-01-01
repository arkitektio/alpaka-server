"""Remember and forget, for the person who assigned the task; and one's own instructions."""

from .instructions import set_my_instructions
from .memory import forget, remember

__all__ = ["forget", "remember", "set_my_instructions"]
