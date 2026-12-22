import logging

from ri_sdk_codegen import config
from ri_sdk_codegen.codegen_params import get_params
from ri_sdk_codegen.generate import generate


def main() -> None:
    params = get_params()
    logging.basicConfig(
        level=logging.DEBUG if params.verbose else logging.INFO,
        datefmt=config.DATE_FORMAT,
        format=config.LOG_FORMAT,
    )
    generate(params)


if __name__ == "__main__":
    main()
