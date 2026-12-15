"""Expose the human-readable 'data catch' directory as data.<module>."""
from pathlib import Path

__path__.append(str(Path(__file__).parent / "data catch"))
