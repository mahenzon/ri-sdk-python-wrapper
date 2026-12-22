import dataclasses


@dataclasses.dataclass(frozen=True)
class SensorVoltageSensorVoltageResult:
    # Код ошибки. При успехе всегда 0
    error_code: int
    # voltage - Указатель на значение напряжения в цепи (Вольт)
    voltage: float = 0.0
