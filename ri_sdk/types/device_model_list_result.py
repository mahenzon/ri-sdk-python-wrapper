import dataclasses


@dataclasses.dataclass(frozen=True)
class DeviceModelListResult:
    # Код ошибки. При успехе всегда 0
    error_code: int
    # modelList - Список доступных моделей устройства
    model_list: str = ""
