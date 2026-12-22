import logging

from ri_sdk_codegen.codegen_params import get_params
from ri_sdk_codegen.generate import generate


def main() -> None:
    params = get_params()
    logging.basicConfig(
        level=logging.DEBUG if params.verbose else logging.INFO,
        datefmt="%Y-%m-%d %H:%M:%S",
        format=(
            "[%(asctime)s.%(msecs)03d] %(module)s:%(lineno)d "
            "%(levelname)s - %(message)s"
        ),
    )
    generate(params)


if __name__ == "__main__":
    main()
