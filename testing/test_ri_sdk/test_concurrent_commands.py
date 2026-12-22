from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

import pytest

from ri_sdk import Calibration, HandCalibration, RoboHand, SimulatedSDK


class PausedTurnSDK(SimulatedSDK):
    """Hold the first turn between dispatch and the wrapper's position update."""

    def __init__(self) -> None:
        super().__init__()
        self.dispatched = Event()
        self.resume = Event()

    def exec_servo_drive_turn_with_relative_speed(
        self, descriptor, angle, speed
    ) -> None:
        super().exec_servo_drive_turn_with_relative_speed(descriptor, angle, speed)
        if not self.dispatched.is_set():
            self.dispatched.set()
            assert self.resume.wait(5)


def overlap(hand, sdk, command):
    started = Event()
    finished = Event()

    def second() -> None:
        started.set()
        try:
            command()
        finally:
            finished.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first_turn = pool.submit(hand.base.turn, 15)
        try:
            assert sdk.dispatched.wait(5)
            pending = pool.submit(second)
            assert started.wait(5)
            assert not finished.wait(0.1), "Command raced with an unfinished turn"
        finally:
            sdk.resume.set()
        first_turn.result(timeout=5)
        return pending


def test_overlapping_relative_moves_check_the_latest_position():
    sdk = PausedTurnSDK()
    limits = HandCalibration(base=Calibration(1500, -20, 20))
    with RoboHand.connect(sdk=sdk, calibration=limits) as hand:
        hand.base.home()
        pending = overlap(hand, sdk, lambda: hand.base.turn(10))
        with pytest.raises(ValueError, match="angle"):
            pending.result()
        hand.base.move_to(-20)
        assert hand.base.angle == limits.base.min_angle
        assert sdk.commands[-3:] == [
            ("pulse", 3, (1500,)),
            ("turn", 3, (15, 30)),
            ("turn", 3, (-35, 30)),
        ]


def test_concurrent_home_cannot_be_overwritten_by_a_late_turn():
    sdk = PausedTurnSDK()
    with RoboHand.connect(sdk=sdk) as hand:
        overlap(hand, sdk, hand.base.home).result()
        assert hand.base.angle == 0
        assert sdk.commands[-1] == ("pulse", 3, (1500,))


def test_close_waits_for_in_flight_commands():
    sdk = PausedTurnSDK()
    with RoboHand.connect(sdk=sdk) as hand:
        overlap(hand, sdk, hand.close).result()
        assert not sdk.active
        with pytest.raises(RuntimeError, match="closed"):
            hand.arm.turn(1)


def test_reentrant_turn_cannot_change_the_cached_position():
    sdk = SimulatedSDK()
    limits = HandCalibration(base=Calibration(1500, -20, 20))
    first_angle = 15
    turn = sdk.exec_servo_drive_turn_with_relative_speed
    with RoboHand.connect(sdk=sdk, calibration=limits) as hand:

        def callback(*args: int) -> None:
            turn(*args)
            if args[1] == first_angle:
                with pytest.raises(RuntimeError, match="in progress"):
                    hand.base.turn(10)

        with patch.object(
            sdk, "exec_servo_drive_turn_with_relative_speed", side_effect=callback
        ):
            hand.base.turn(first_angle)
        assert hand.base.angle == first_angle
        hand.base.move_to(-20)
        assert sdk.commands[-3:] == [
            ("pulse", 3, (1500,)),
            ("turn", 3, (15, 30)),
            ("turn", 3, (-35, 30)),
        ]


def test_reentrant_close_during_homing_keeps_descriptors_alive(mocker):
    sdk = SimulatedSDK()
    with RoboHand.connect(sdk=sdk) as hand:

        def close_during_pulse(*_args: int) -> None:
            with pytest.raises(RuntimeError, match="in progress"):
                hand.close()
            assert sdk.active

        mocker.patch.object(
            sdk, "exec_servo_drive_turn_by_pulse", side_effect=close_during_pulse
        )
        hand.base.turn(5)
        assert sdk.commands[-1] == ("turn", 3, (5, 30))
    assert not sdk.active
