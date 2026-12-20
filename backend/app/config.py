import os


_TRUE_VALUES = {"1", "true", "yes", "on"}


def feature_enabled(name: str, default: bool = True) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in _TRUE_VALUES
