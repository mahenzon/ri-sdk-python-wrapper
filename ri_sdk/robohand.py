"""Synchronous control of the four MG90S servos and RGB LED on a RoboHand."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from threading import Lock, RLock
from types import TracebackType
from typing import NoReturn, Union

from ri_sdk import contrib
from ri_sdk.exceptions import MethodCallError
from ri_sdk.sdk_wrapper import RoboIntellectSDK
from ri_sdk.simulation import SimulatedSDK

SDK = Union[RoboIntellectSDK, SimulatedSDK]
_native_session = Lock()


def _check(name: str, value: int, minimum: int, maximum: int) -> None:
    if type(value) is not int or not minimum <= value <= maximum:
        msg = f"{name} must be an integer between {minimum} and {maximum}"
        raise ValueError(msg)


@dataclass(frozen=True)
class Calibration:
    """Neutral pulse in microseconds and allowed angles relative to neutral."""

    neutral_pulse: int
    min_angle: int
    max_angle: int

    def __post_init__(self) -> None:
        # MG90S has about 2444 us of travel over 219 degrees. Round up
        # to 12 us per degree when checking room on either side of neutral.
        _check("neutral_pulse", self.neutral_pulse, 267, 2711)
        _check("min_angle", self.min_angle, -((self.neutral_pulse - 267) // 12), 0)
        _check("max_angle", self.max_angle, 0, (2711 - self.neutral_pulse) // 12)
        if self.min_angle == self.max_angle:
            msg = "Calibration must allow some motion"
            raise ValueError(msg)


@dataclass(frozen=True)
class HandCalibration:
    base: Calibration = field(default_factory=lambda: Calibration(1500, -90, 90))
    claw: Calibration = field(default_factory=lambda: Calibration(1500, -15, 15))
    pull: Calibration = field(default_factory=lambda: Calibration(2000, -45, 45))
    arm: Calibration = field(default_factory=lambda: Calibration(1000, -45, 45))

    def __post_init__(self) -> None:
        for joint in ("base", "claw", "pull", "arm"):
            if not isinstance(getattr(self, joint), Calibration):
                msg = f"{joint} must be a Calibration"
                raise TypeError(msg)


def _validated_settings(settings: HandCalibration) -> HandCalibration:
    # Validate a snapshot even when a subclass overrides __post_init__.
    def snapshot(joint: Calibration) -> Calibration:
        if not isinstance(joint, Calibration):
            msg = "Expected a Calibration for each joint"
            raise TypeError(msg)
        return Calibration(joint.neutral_pulse, joint.min_angle, joint.max_angle)

    return HandCalibration(
        base=snapshot(settings.base),
        claw=snapshot(settings.claw),
        pull=snapshot(settings.pull),
        arm=snapshot(settings.arm),
    )


class _LiveHandle:
    def __copy__(self) -> NoReturn:
        msg = "Cannot copy a live RoboHand or component. Use the original handle."
        raise TypeError(msg)


class Servo(_LiveHandle):
    def __init__(
        self, hand: RoboHand, descriptor: int, calibration: Calibration
    ) -> None:
        self._hand = hand
        self._descriptor = descriptor
        self._calibration = calibration
        self._angle: int | None = None

    @property
    def angle(self) -> int | None:
        """Last commanded angle relative to neutral, unknown until the first motion."""
        with self._hand._lock:
            return self._angle

    def home(self) -> None:
        with self._hand._command():
            self._home()

    def _home(self) -> None:
        self._angle = None
        self._hand._sdk.exec_servo_drive_turn_by_pulse(
            self._descriptor,
            self._calibration.neutral_pulse,
        )
        self._angle = 0

    def turn(self, angle: int, speed: int = 30) -> None:
        """Move by signed degrees at 1-100% speed. A zero turn never moves."""
        self._move(angle, speed, relative=True)

    def move_to(self, angle: int, speed: int = 30) -> None:
        """Move to a calibrated angle. Zero is neutral."""
        self._move(angle, speed, relative=False)

    def _move(self, angle: int, speed: int, *, relative: bool) -> None:
        with self._hand._command():
            _check("speed", speed, 1, 100)
            current = self._angle or 0  # An unknown position will be homed first.
            if relative:
                _check("angle", angle, -219, 219)
                if angle == 0:
                    return
                angle += current
            _check(
                "angle", angle, self._calibration.min_angle, self._calibration.max_angle
            )
            if self._angle is None:
                self._home()
            delta = angle - current
            if delta:
                # After an interrupted motion we must establish neutral again.
                self._angle = None
                self._hand._sdk.exec_servo_drive_turn_with_relative_speed(
                    self._descriptor,
                    delta,
                    speed,
                )
                self._angle = angle


class Claw(Servo):
    def open(self, speed: int = 30) -> None:
        self.move_to(self._calibration.max_angle, speed)

    def close(self, speed: int = 30) -> None:
        self.move_to(self._calibration.min_angle, speed)


class RGBLed(_LiveHandle):
    def __init__(self, hand: RoboHand, descriptor: int) -> None:
        self._hand = hand
        self._descriptor = descriptor
        self._color = (0, 0, 0)

    @property
    def color(self) -> tuple[int, int, int]:
        with self._hand._lock:
            return self._color

    @color.setter
    def color(self, value: tuple[int, int, int]) -> None:
        with self._hand._command():
            red, green, blue = value
            for channel in (red, green, blue):
                _check("RGB channel", channel, 0, 255)
            self._hand._sdk.exec_rgb_led_single_pulse(
                self._descriptor,
                red,
                green,
                blue,
                duration=0,
                run_async=True,
            )
            self._color = red, green, blue


def _create(sdk: SDK, cleanup: ExitStack, group: str, device: str, model: str) -> int:
    descriptor = sdk.create_model_component(group, device, model).descriptor
    cleanup.callback(sdk.destroy_component, descriptor)
    return descriptor


def _connect_pwm(sdk: SDK, cleanup: ExitStack, adapter: str | None, address: int) -> int:
    first_error = None
    for model in (adapter,) if adapter else ("ch341", "cp2112"):
        with ExitStack() as attempt:
            try:
                controller = _create(sdk, attempt, "connector", "i2c_adapter", model)
                pwm = _create(sdk, attempt, "connector", "pwm", "pca9685")
                sdk.link_pwm_to_controller(pwm, controller, address)
            except MethodCallError as exc:
                if adapter:
                    raise
                if first_error is not None:
                    raise exc from first_error
                first_error = exc
                continue
            attempt.callback(sdk.sigmod_pwm_reset_all, pwm)
            cleanup.enter_context(attempt.pop_all())
            return pwm
    msg = "No I2C adapters configured"
    raise RuntimeError(msg)


class RoboHand(_LiveHandle):
    """Own one SDK session. Use connect() as a context manager."""

    def __init__(
        self,
        sdk: SDK,
        cleanup: ExitStack,
        pwm: int,
        calibration: HandCalibration,
    ) -> None:
        self._sdk = sdk
        self._cleanup = cleanup
        # A callback may read state, but must not interrupt a command or close.
        self._lock = RLock()
        self._command_active = False
        self._closed = False
        led = _create(sdk, cleanup, "executor", "led", "ky016")
        sdk.link_led_to_controller(led, pwm, 15, 14, 13)
        cleanup.callback(sdk.exec_rgb_led_stop, led)
        self.led = RGBLed(self, led)

        def servo(port: int) -> int:
            descriptor = _create(sdk, cleanup, "executor", "servodrive", "mg90s")
            sdk.link_servodrive_to_controller(descriptor, pwm, port)
            return descriptor

        self.base = Servo(self, servo(0), calibration.base)
        self.claw = Claw(self, servo(1), calibration.claw)
        self.pull = Servo(self, servo(2), calibration.pull)
        self.arm = Servo(self, servo(3), calibration.arm)

    @classmethod
    def connect(
        cls,
        *,
        sdk: SDK | None = None,
        adapter: str | None = None,
        address: int = 0x40,
        calibration: HandCalibration = HandCalibration(),
    ) -> RoboHand:
        """Open hardware or use the supplied SDK, including SimulatedSDK."""
        if not isinstance(calibration, HandCalibration):
            msg = "calibration must be a HandCalibration"
            raise TypeError(msg)
        calibration = _validated_settings(calibration)
        _check("I2C address", address, 0x08, 0x77)
        if adapter not in (None, "ch341", "cp2112"):
            msg = "Expected adapter ch341 or cp2112"
            raise ValueError(msg)
        with ExitStack() as cleanup:
            if sdk is None:
                sdk = RoboIntellectSDK(contrib.get_lib())
            if not isinstance(sdk, SimulatedSDK):
                if not _native_session.acquire(blocking=False):
                    msg = "A native RoboHand session is already active"
                    raise RuntimeError(msg)
                cleanup.callback(_native_session.release)
            sdk.init_sdk(log_level=0)
            cleanup.callback(sdk.destroy_sdk, is_force=True)
            pwm = _connect_pwm(sdk, cleanup, adapter, address)
            hand = cls(sdk, cleanup, pwm, calibration)
            hand._cleanup = cleanup.pop_all()
        return hand

    @classmethod
    def simulated(cls, *, calibration: HandCalibration = HandCalibration()) -> RoboHand:
        return cls.connect(sdk=SimulatedSDK(), calibration=calibration)

    def _ensure_available(self) -> None:
        if self._closed:
            msg = "RoboHand is closed"
            raise RuntimeError(msg)
        if self._command_active:
            msg = "A RoboHand command is already in progress"
            raise RuntimeError(msg)

    @contextmanager
    def _command(self) -> Iterator[None]:
        with self._lock:
            self._ensure_available()
            self._command_active = True
            try:
                yield
            finally:
                self._command_active = False

    def close(self) -> None:
        self.__exit__(None, None, None)

    def __enter__(self) -> RoboHand:
        with self._lock:
            self._ensure_available()
            return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        with self._lock:
            if not self._closed:
                self._ensure_available()
                self._closed = True
                self._cleanup.__exit__(exc_type, exc_value, traceback)
