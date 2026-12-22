"""Simulate the sequence by default. Check calibration before enabling hardware."""

import argparse
import logging

from ri_sdk import RoboHand


def run(hand: RoboHand) -> None:
    hand.led.color = (255, 0, 255)
    hand.base.turn(angle=75, speed=30)
    hand.arm.turn(angle=-40, speed=50)
    hand.claw.open()
    hand.claw.close()
    hand.led.color = (255, 0, 0)
    logging.info(
        "Base %s°, arm %s°, claw %s°", hand.base.angle, hand.arm.angle, hand.claw.angle
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--hardware", action="store_true", help="Move a connected robot")
    hardware = parser.parse_args().hardware
    with RoboHand.connect() if hardware else RoboHand.simulated() as robot:
        run(robot)
