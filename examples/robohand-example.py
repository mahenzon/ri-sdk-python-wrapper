"""Low-level RoboHand example. Run only with a clear workspace and a CH341."""

from __future__ import annotations

import argparse
from contextlib import ExitStack

from ri_sdk import RoboIntellectSDK, SimulatedSDK, contrib


def run(sdk: RoboIntellectSDK | SimulatedSDK) -> None:
    with ExitStack() as cleanup:
        sdk.init_sdk(log_level=0)
        cleanup.callback(sdk.destroy_sdk, is_force=True)

        def create(group: str, device: str, model: str) -> int:
            descriptor = sdk.create_model_component(group, device, model).descriptor
            cleanup.callback(sdk.destroy_component, descriptor)
            return descriptor

        adapter = create("connector", "i2c_adapter", "ch341")
        pwm = create("connector", "pwm", "pca9685")
        sdk.link_pwm_to_controller(pwm, adapter, addr=0x40)
        cleanup.callback(sdk.sigmod_pwm_reset_all, pwm)
        led = create("executor", "led", "ky016")
        sdk.link_led_to_controller(led, pwm, rport=15, gport=14, bport=13)
        cleanup.callback(sdk.exec_rgb_led_stop, led)
        base = create("executor", "servodrive", "mg90s")
        sdk.link_servodrive_to_controller(base, pwm, port=0)

        sdk.exec_rgb_led_single_pulse(led, 255, 0, 255, duration=0, run_async=True)
        sdk.exec_servo_drive_turn_by_pulse(base, pulse=1500)
        # Relative speed is a percentage of maximum speed.
        sdk.exec_servo_drive_turn_with_relative_speed(base, angle=15, speed=30)
        sdk.exec_servo_drive_turn_with_relative_speed(base, angle=-15, speed=30)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--hardware", action="store_true", help="Move a connected robot")
    run(
        RoboIntellectSDK(contrib.get_lib())
        if parser.parse_args().hardware
        else SimulatedSDK()
    )
