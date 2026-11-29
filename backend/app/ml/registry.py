import logging
from typing import Dict, Type

logger = logging.getLogger("app.ml.registry")

class DatasetRegistryException(Exception):
    pass

class DatasetRegistry:
    _builders: Dict[str, Type] = {}

    @classmethod
    def register(cls, service_type: str, builder_cls: Type) -> None:
        """
        Registers a builder class under the specified service type.
        Prevents duplicate registrations.
        """
        key = service_type.strip().lower()
        if key in cls._builders:
            raise DatasetRegistryException(
                f"Duplicate dataset builder registration for service type '{service_type}': "
                f"class {cls._builders[key].__name__} is already registered."
            )
        cls._builders[key] = builder_cls
        logger.info(f"Registered dataset builder class '{builder_cls.__name__}' for service type '{service_type}'.")

    @classmethod
    def get_builder(cls, service_type: str) -> Type:
        """
        Resolves the correct builder class by service type.
        Provides clear errors for unknown service types.
        """
        key = service_type.strip().lower()
        if key not in cls._builders:
            registered_types = list(cls._builders.keys())
            raise DatasetRegistryException(
                f"No dataset builder registered for service type '{service_type}'. "
                f"Registered service types: {registered_types}."
            )
        return cls._builders[key]

    @classmethod
    def clear(cls) -> None:
        """Clears all registrations in the registry (primarily for testing purposes)."""
        cls._builders.clear()
