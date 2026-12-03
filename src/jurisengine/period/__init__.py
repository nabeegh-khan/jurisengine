"""Overtime over a period (DESIGN 5.20): a structured calculation over a JSON hours record, each
period line citing its section. Separate from /answer; nothing here changes the service."""
from .calculate import calculate

__all__ = ["calculate"]
