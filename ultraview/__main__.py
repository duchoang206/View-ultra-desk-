"""Entry point: python -m ultraview"""

import logging

from .inputctl import enable_dpi_awareness


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    enable_dpi_awareness()  # must run before any window or screen capture exists
    from .app import App

    App().run()


if __name__ == "__main__":
    main()
