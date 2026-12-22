"""Small in-memory implementation of the SDK operations used by RoboHand."""

from __future__ import annotations

from ri_sdk import types
from ri_sdk.exceptions import MethodCallError


class SimulatedSDK:
    """Track components and commands without loading the native library."""

    def __init__(self) -> None:
        self.active = False
        self.components: dict[int, str] = {}
        self.commands: list[tuple[str, int, tuple[int, ...]]] = []
        self._next = 0

    def init_sdk(self, log_level: int) -> None:  # noqa: ARG002
        if self.active:
            msg = "Simulator already running"
            raise RuntimeError(msg)
        self.active = True

    def destroy_sdk(self, is_force: bool) -> None:
        # SDK 1.0.0.405 keeps registry slots even after individual destruction.
        if self._next and not is_force:
            raise MethodCallError(
                110005, b"ComponentRegistryIsNotEmpty", "RI_SDK_DestroySDK"
            )
        self.components.clear()
        self._next = 0
        self.active = False

    def _require_active(self) -> None:
        if not self.active:
            msg = "Simulator not initialized"
            raise RuntimeError(msg)

    def create_model_component(
        self,
        group: str,
        device_name: str,
        model_name: str,
    ) -> types.CreateModelComponentResult:
        self._require_active()
        descriptor = self._next
        self._next += 1
        self.components[descriptor] = f"{group}/{device_name}/{model_name}"
        return types.CreateModelComponentResult(0, descriptor)

    def destroy_component(self, descriptor: int) -> None:
        self._require_active()
        if self.components.pop(descriptor, None) is None:
            raise MethodCallError(
                110002, b"ComponentNotFound", "RI_SDK_DestroyComponent"
            )

    def _record(self, action: str, descriptor: int, *args: int) -> None:
        self._require_active()
        if descriptor not in self.components:
            msg = f"Unknown component {descriptor}"
            raise ValueError(msg)
        self.commands.append((action, descriptor, args))

    def _link(
        self,
        action: str,
        method: str,
        error_code: int,
        descriptor: int,
        controller: int,
        *args: int,
    ) -> None:
        self._require_active()
        if descriptor not in self.components or controller not in self.components:
            raise MethodCallError(error_code, b"ComponentNotFound", method)
        self.commands.append((action, descriptor, (controller, *args)))

    def link_pwm_to_controller(self, descriptor: int, to: int, addr: int) -> None:
        self._link(
            "link_pwm", "RI_SDK_LinkPWMToController", 130001, descriptor, to, addr
        )

    def link_led_to_controller(
        self,
        descriptor: int,
        pwm: int,
        rport: int,
        gport: int,
        bport: int,
    ) -> None:
        self._link(
            "link_led",
            "RI_SDK_LinkLedToController",
            130004,
            descriptor,
            pwm,
            rport,
            gport,
            bport,
        )

    def link_servodrive_to_controller(
        self, descriptor: int, pwm: int, port: int
    ) -> None:
        self._link(
            "link_servo",
            "RI_SDK_LinkServodriveToController",
            130004,
            descriptor,
            pwm,
            port,
        )

    def exec_servo_drive_turn_by_pulse(self, descriptor: int, pulse: int) -> None:
        self._record("pulse", descriptor, pulse)

    def exec_servo_drive_turn_with_relative_speed(
        self,
        descriptor: int,
        angle: int,
        speed: int,
    ) -> None:
        self._record("turn", descriptor, angle, speed)

    def exec_rgb_led_single_pulse(
        self,
        descriptor: int,
        r: int,
        g: int,
        b: int,
        duration: int,
        run_async: bool,
    ) -> None:
        self._record("color", descriptor, r, g, b, duration, run_async)

    def exec_rgb_led_stop(self, descriptor: int) -> None:
        self._record("stop_led", descriptor)

    def sigmod_pwm_reset_all(self, descriptor: int) -> None:
        self._record("reset_pwm", descriptor)
