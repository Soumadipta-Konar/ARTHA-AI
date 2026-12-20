"""Phase 1 smoke tests verifying environment setup and backend package imports."""

import importlib
import sys


def test_python_version_supported() -> None:
    """Verify Python runtime meets minimum version requirement."""
    assert sys.version_info >= (3, 11)


def test_backend_packages_importable() -> None:
    """Verify core backend modular packages can be imported cleanly."""
    packages = [
        "app",
        "app.agents",
        "app.api",
        "app.api.routes",
        "app.api.schemas",
        "app.core",
        "app.database",
        "app.game_theory",
        "app.negotiation",
        "app.rag",
        "app.reinforcement_learning",
        "app.services",
    ]
    for pkg in packages:
        module = importlib.import_module(pkg)
        assert module is not None
