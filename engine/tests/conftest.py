import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-golden",
        action="store_true",
        default=False,
        help=(
            "Write the engine's output into the golden scenarios' expected sections. "
            "Refused for an existing scenario unless ENGINE_VERSION was bumped "
            "(see engine/tests/golden/README.md)."
        ),
    )
