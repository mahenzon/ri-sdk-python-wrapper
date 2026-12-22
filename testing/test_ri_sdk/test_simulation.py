"""Registry and link behavior observed on Linux RI SDK 1.0.0.405."""

import pytest

from ri_sdk import SimulatedSDK
from ri_sdk.exceptions import MethodCallError


def test_non_forced_shutdown_keeps_the_used_registry_alive():
    sdk = SimulatedSDK()
    sdk.init_sdk(0)
    servo = sdk.create_model_component("executor", "servodrive", "mg90s").descriptor
    with pytest.raises(MethodCallError, match="RI_SDK_DestroySDK.*110005"):
        sdk.destroy_sdk(False)
    assert sdk.active
    sdk.exec_servo_drive_turn_by_pulse(servo, 1500)
    sdk.destroy_component(servo)
    with pytest.raises(MethodCallError, match="RI_SDK_DestroyComponent.*110002"):
        sdk.destroy_component(servo)
    with pytest.raises(MethodCallError, match="110005"):
        sdk.destroy_sdk(False)
    sdk.destroy_sdk(True)
    with pytest.raises(RuntimeError, match="not initialized"):
        sdk.exec_servo_drive_turn_by_pulse(servo, 1500)
    assert sdk.commands == [("pulse", servo, (1500,))]
    sdk.init_sdk(0)
    sdk.destroy_sdk(False)
    assert not sdk.active


@pytest.mark.parametrize(
    ("device", "model", "method", "args", "error"),
    [
        (
            "pwm",
            "pca9685",
            "link_pwm_to_controller",
            (64,),
            "LinkPWMToController.*130001",
        ),
        (
            "led",
            "ky016",
            "link_led_to_controller",
            (15, 14, 13),
            "LinkLedToController.*130004",
        ),
        (
            "servodrive",
            "mg90s",
            "link_servodrive_to_controller",
            (3,),
            "LinkServodriveToController.*130004",
        ),
    ],
)
def test_link_requires_both_components(device, model, method, args, error):
    sdk = SimulatedSDK()
    sdk.init_sdk(0)
    group = "connector" if device == "pwm" else "executor"
    component = sdk.create_model_component(group, device, model).descriptor
    link = getattr(sdk, method)
    for endpoints in [(component, 999), (999, component)]:
        with pytest.raises(MethodCallError, match=error):
            link(*endpoints, *args)
    assert not sdk.commands
    sdk.destroy_sdk(True)
    assert not sdk.components
