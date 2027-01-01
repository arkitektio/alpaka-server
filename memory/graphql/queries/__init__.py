"""Read-side resolvers for the memory app."""

from .instructions import instructions, my_instructions
from .memory import memory, whom

__all__ = ["instructions", "memory", "my_instructions", "whom"]
