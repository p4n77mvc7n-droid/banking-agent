"""Compatibility entry point. Use python -m data.pipeline for new callers."""
from data.pipeline import latest, main, run

__all__ = ["latest", "run", "main"]

if __name__ == "__main__":
    main()
