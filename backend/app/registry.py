class ServiceRegistry:
    _collectors = {}
    _strategies = {}
    _executors = {}

    @classmethod
    def register_collector(cls, service_name: str, collector_cls):
        cls._collectors[service_name.lower()] = collector_cls

    @classmethod
    def register_strategy(cls, service_name: str, strategy_cls):
        cls._strategies[service_name.lower()] = strategy_cls

    @classmethod
    def register_executor(cls, service_name: str, executor_cls):
        cls._executors[service_name.lower()] = executor_cls

    @classmethod
    def get_collector(cls, service_name: str):
        return cls._collectors.get(service_name.lower())

    @classmethod
    def get_strategy(cls, service_name: str):
        return cls._strategies.get(service_name.lower())

    @classmethod
    def get_executor(cls, service_name: str):
        return cls._executors.get(service_name.lower())

    @classmethod
    def list_services(cls):
        return list(cls._collectors.keys())
