import runpy
import sys
from copy import copy
from pathlib import Path
from types import SimpleNamespace
from typing import NoReturn
from unittest.mock import call

import pytest

from ri_sdk import Calibration, HandCalibration, RoboHand, SimulatedSDK
from ri_sdk.exceptions import MethodCallError


def failure():
    return MethodCallError(13, b"not connected", "test")


def test_complete_simulation_and_cleanup(mocker):
    sdk = SimulatedSDK()
    destroy = mocker.spy(sdk, "destroy_component")
    with RoboHand.connect(sdk=sdk) as hand:
        assert hand.base.angle is None
        assert sdk.commands == [
            ("link_pwm", 1, (0, 0x40)),
            ("link_led", 2, (1, 15, 14, 13)),
            *(("link_servo", i + 3, (1, i)) for i in range(4)),
        ]
        hand.led.color = (255, 0, 255)
        hand.base.turn(angle=75, speed=30)
        hand.arm.turn(angle=-40, speed=50)
        hand.claw.open()
        hand.claw.close()
        hand.pull.home()
        assert hand.led.color == (255, 0, 255)
        assert (hand.base.angle, hand.arm.angle, hand.claw.angle) == (75, -40, -15)
        assert sdk.commands[6:] == [
            ("color", 2, (255, 0, 255, 0, True)),
            ("pulse", 3, (1500,)),
            ("turn", 3, (75, 30)),
            ("pulse", 6, (1000,)),
            ("turn", 6, (-40, 50)),
            ("pulse", 4, (1500,)),
            ("turn", 4, (15, 30)),
            ("turn", 4, (-30, 30)),
            ("pulse", 5, (2000,)),
        ]
    hand.close()
    assert not sdk.active
    assert not sdk.components
    assert destroy.call_args_list == [call(i) for i in reversed(range(7))]
    assert sdk.commands[-2:] == [("stop_led", 2, ()), ("reset_pwm", 1, ())]
    with pytest.raises(RuntimeError, match="closed"):
        hand.base.home()
    with pytest.raises(RuntimeError, match="closed"):
        hand.led.color = (0, 0, 0)
    with pytest.raises(RuntimeError, match="closed"):
        hand.__enter__()


def test_zero_turn_preserves_unknown_and_known_positions():
    sdk = SimulatedSDK()
    with RoboHand.connect(sdk=sdk) as hand:
        initial = list(sdk.commands)
        hand.base.turn(0)
        assert hand.base.angle is None
        assert sdk.commands == initial

        hand.base.move_to(0)
        assert hand.base.angle == 0
        assert sdk.commands[len(initial) :] == [("pulse", 3, (1500,))]

        angle = 15
        hand.base.turn(angle)
        moved = list(sdk.commands)
        hand.base.turn(0)
        assert hand.base.angle == angle
        assert sdk.commands == moved
        with pytest.raises(ValueError, match="speed"):
            hand.base.turn(0, speed=0)

    with pytest.raises(RuntimeError, match="closed"):
        hand.base.turn(0)


def test_calibrated_limits():
    sdk = SimulatedSDK()
    settings = HandCalibration(base=Calibration(1350, -20, 10))
    with RoboHand.connect(sdk=sdk, calibration=settings) as hand:
        linked = list(sdk.commands)
        for angle, speed in [(0, 0), (1, 101), (11, 50), (-21, 100), (True, 1)]:
            with pytest.raises(ValueError, match="angle|speed"):
                hand.base.turn(angle, speed)
        for color in [(0, 1, 256), (-1, 0, 0), (True, 0, 0)]:
            with pytest.raises(ValueError, match="RGB"):
                hand.led.color = color
        assert sdk.commands == linked
        hand.base.turn(10, speed=100)
        assert sdk.commands[-2] == ("pulse", 3, (1350,))
        with pytest.raises(ValueError, match="angle"):
            hand.base.turn(1)
        hand.base.move_to(-20, speed=1)
        assert sdk.commands[-1] == ("turn", 3, (-30, 1))
        hand.base.move_to(-20)
        assert len(sdk.commands) == len(linked) + 3


@pytest.mark.parametrize(
    "values",
    [(0, -10, 10), (1500, 0, 0), (1000, -90, 50), (2000, -30, 100)],
)
def test_invalid_calibration(values):
    with pytest.raises(ValueError, match="angle|pulse|motion"):
        Calibration(*values)


def test_discovery_releases_failed_attempt(mocker):
    sdk = SimulatedSDK()
    link = mocker.patch.object(
        sdk, "link_pwm_to_controller", side_effect=[failure(), None]
    )
    with RoboHand.connect(sdk=sdk, address=0x41):
        assert link.call_args_list == [call(1, 0, 0x41), call(3, 2, 0x41)]
        assert 0 not in sdk.components
        assert 1 not in sdk.components
        assert sdk.components[2].endswith("cp2112")


def test_explicit_adapter_does_not_fall_back(mocker):
    sdk = SimulatedSDK()
    link = mocker.patch.object(sdk, "link_pwm_to_controller", side_effect=failure())
    with pytest.raises(MethodCallError):
        RoboHand.connect(sdk=sdk, adapter="ch341")
    link.assert_called_once()
    assert not sdk.active
    assert not sdk.components


def test_failed_discovery_preserves_both_adapter_errors(mocker):
    sdk = SimulatedSDK()
    ch341, cp2112 = failure(), failure()
    mocker.patch.object(sdk, "link_pwm_to_controller", side_effect=[ch341, cp2112])
    with pytest.raises(MethodCallError) as exc:
        RoboHand.connect(sdk=sdk)
    assert exc.value is cp2112
    assert exc.value.__cause__ is ch341
    assert not sdk.active
    assert not sdk.components


def test_partial_connection_rolls_back(mocker):
    sdk = SimulatedSDK()
    destroy = mocker.spy(sdk, "destroy_component")
    mocker.patch.object(
        sdk, "link_servodrive_to_controller", side_effect=[None, failure()]
    )
    with pytest.raises(MethodCallError):
        RoboHand.connect(sdk=sdk)
    assert destroy.call_args_list == [call(i) for i in reversed(range(5))]
    assert not sdk.active


def test_exit_still_cleans_up_if_led_stop_fails(mocker):
    sdk = SimulatedSDK()
    mocker.patch.object(sdk, "exec_rgb_led_stop", side_effect=failure())
    hand = RoboHand.connect(sdk=sdk)
    with pytest.raises(MethodCallError):
        hand.close()
    assert sdk.commands[-1][0] == "reset_pwm"
    assert not sdk.active
    hand.close()


def test_cleanup_errors_keep_the_failed_command_in_context(mocker):
    sdk = SimulatedSDK()
    turn, stop, reset = failure(), failure(), failure()
    mocker.patch.object(
        sdk, "exec_servo_drive_turn_with_relative_speed", side_effect=turn
    )
    mocker.patch.object(sdk, "exec_rgb_led_stop", side_effect=stop)
    mocker.patch.object(sdk, "sigmod_pwm_reset_all", side_effect=reset)
    with pytest.raises(MethodCallError) as exc, RoboHand.connect(sdk=sdk) as hand:
        hand.arm.turn(10)
    assert exc.value is reset
    assert reset.__context__ is stop
    assert stop.__context__ is turn
    assert not sdk.active
    assert not sdk.components
    hand.close()


def test_failed_motion_invalidates_position(mocker):
    sdk = SimulatedSDK()
    with RoboHand.connect(sdk=sdk) as hand:
        mocker.patch.object(
            sdk, "exec_servo_drive_turn_with_relative_speed", side_effect=failure()
        )
        with pytest.raises(MethodCallError):
            hand.arm.turn(10)
        assert hand.arm.angle is None
        interrupted = list(sdk.commands)
        hand.arm.turn(0)
        assert sdk.commands == interrupted
        assert hand.arm.angle is None


def test_native_session_exclusive_and_released_after_error(mocker):
    sdk = mocker.MagicMock()
    mocker.patch("ri_sdk.robohand.contrib.get_lib", return_value=mocker.Mock())
    mocker.patch("ri_sdk.robohand.RoboIntellectSDK", return_value=sdk)

    def interrupted_session() -> NoReturn:
        with RoboHand.connect():
            with pytest.raises(RuntimeError, match="already active"):
                RoboHand.connect()
            raise failure()

    with pytest.raises(MethodCallError):
        interrupted_session()
    sdk.destroy_sdk.assert_called_once_with(is_force=True)
    with RoboHand.connect():
        pass


@pytest.mark.parametrize("name", ["robohand-example.py", "robohand-class-example.py"])
def test_example_simulation(name, mocker, monkeypatch):
    library = mocker.patch("ri_sdk.contrib.get_lib", side_effect=AssertionError)
    monkeypatch.setattr(sys, "argv", [name])
    path = Path(__file__).resolve().parents[2] / "examples" / name
    runpy.run_path(str(path), run_name="__main__")
    library.assert_not_called()


@pytest.mark.parametrize("joint", ["base", "claw", "pull", "arm"])
def test_hand_calibration_rejects_unvalidated_joints(joint):
    invalid = SimpleNamespace(neutral_pulse=9000, min_angle=-900, max_angle=900)
    with pytest.raises(TypeError, match=joint):
        HandCalibration(**{joint: invalid})


def test_invalid_hand_calibration_rejected_before_hardware_access(mocker):
    library = mocker.patch("ri_sdk.contrib.get_lib", side_effect=AssertionError)
    with pytest.raises(TypeError, match="HandCalibration"):
        RoboHand.connect(calibration={})
    library.assert_not_called()


def test_connect_revalidates_derived_calibrations_before_sdk_access(mocker):
    class CustomJoint(Calibration):
        def __post_init__(self) -> None:
            pass

    class CustomHand(HandCalibration):
        def __post_init__(self) -> None:
            pass

    sdk = SimulatedSDK()
    init = mocker.spy(sdk, "init_sdk")
    invalid = HandCalibration(base=CustomJoint(9000, -500, 500))
    with pytest.raises(ValueError, match="neutral_pulse"):
        RoboHand.connect(sdk=sdk, calibration=invalid)
    with pytest.raises(TypeError, match="Calibration"):
        RoboHand.connect(sdk=sdk, calibration=CustomHand(arm=None))
    init.assert_not_called()

    settings = CustomHand(arm=CustomJoint(1350, -15, 15))
    with RoboHand.connect(sdk=sdk, calibration=settings) as hand:
        hand.arm.move_to(-15)
        assert sdk.commands[-2:] == [("pulse", 6, (1350,)), ("turn", 6, (-15, 30))]
        with pytest.raises(ValueError, match="angle"):
            hand.arm.turn(-1)


def test_live_handles_do_not_duplicate_state():
    with RoboHand.simulated() as hand:
        for handle in (hand, hand.base, hand.claw, hand.led):
            with pytest.raises(TypeError, match="cop"):
                copy(handle)


@pytest.mark.parametrize("name", ["robohand-example.py", "robohand-class-example.py"])
def test_example_requires_full_hardware_flag(name, mocker, monkeypatch):
    library = mocker.patch("ri_sdk.contrib.get_lib", side_effect=AssertionError)
    path = Path(__file__).resolve().parents[2] / "examples" / name
    monkeypatch.setattr(sys, "argv", [name, "--hard"])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(path), run_name="__main__")
    usage_error = 2
    assert exc.value.code == usage_error
    library.assert_not_called()
    monkeypatch.setattr(sys, "argv", [name, "--hardware"])
    with pytest.raises(AssertionError):
        runpy.run_path(str(path), run_name="__main__")
    library.assert_called_once_with()
