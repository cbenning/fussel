from typing import Self


class Singleton:
    """Base for the gallery's shared state: Config, Site, Albums, People and Photos.

    Get the one instance from instance(). It is made on first use, and _setup() fills it in.
    """

    _instance = None

    def __init__(self):
        raise RuntimeError("Call instance() instead")

    @classmethod
    def instance(cls) -> Self:
        if cls._instance is None:
            cls._instance = cls.__new__(cls)
            cls._instance._setup()
        return cls._instance

    def _setup(self):
        """Set the new instance's fields. Nothing to do by default."""
