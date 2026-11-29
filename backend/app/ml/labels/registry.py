from typing import Dict, Type

class LabelRegistryException(Exception):
    pass

class LabelRegistry:
    _registry: Dict[str, Type] = {}

    @classmethod
    def register(cls, service_type: str, labeler_cls: Type) -> None:
        """Registers a service labeler class."""
        service_type = service_type.lower()
        if service_type in cls._registry:
            raise LabelRegistryException(
                f"Duplicate labeler registration for service type '{service_type}': "
                f"class {cls._registry[service_type].__name__} is already registered."
            )
        cls._registry[service_type] = labeler_cls

    @classmethod
    def get_labeler(cls, service_type: str) -> Type:
        """Resolves a labeler class by service type."""
        service_type = service_type.lower()
        if service_type not in cls._registry:
            raise LabelRegistryException(
                f"No labeler registered for service type '{service_type}'. "
                f"Registered service types: {list(cls._registry.keys())}"
            )
        return cls._registry[service_type]
