"""Compatibility export for callers using the legacy pattern-list format."""

from .kb_data import load_typologies, patterns_from_typologies


KNOWLEDGE_BASE = patterns_from_typologies(load_typologies())
