# ruff: noqa: E501 - long literal import lines are intentional test data
"""Architecture fitness test: enforces the layer dependency rules with a static AST scan.

Rules (imports of the form ``app.<layer>...``):
  1. domain          -> imports nothing from application, infrastructure, handler or the composition root.
  2. application     -> imports only domain (and itself); no driver libraries (pymongo, qdrant_client, ...).
  3. infrastructure  -> imports only domain (and itself).
  4. handler         -> imports application, domain and the container; never infrastructure.
  5. only the composition root (container.py, engine.py, main.py) may import
     infrastructure from outside the infrastructure package.

No new dependency: it parses source files with ``ast`` and never imports the app modules.
"""
import ast
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2] / "app"
COMPOSITION_ROOT = {"app.container", "app.engine", "app.main"}
DRIVER_LIBRARIES = ("pymongo", "bson", "qdrant_client", "torch", "transformers", "torchscale", "open_clip")

# layer -> app.* packages/modules it may import (its own layer is always allowed)
ALLOWED_APP_IMPORTS = {
    "domain": {"app.domain"},
    "application": {"app.domain", "app.application"},
    "infrastructure": {"app.domain", "app.infrastructure"},
    "handler": {"app.domain", "app.application", "app.handler", "app.container"},
}
FORBID_DRIVERS_IN = {"domain", "application", "handler"}


def _module_name(path: Path) -> str:
    rel = path.relative_to(APP_DIR.parent).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _layer(module: str) -> str | None:
    parts = module.split(".")
    if len(parts) > 1 and parts[1] in ALLOWED_APP_IMPORTS:
        return parts[1]
    return None


def _imported_modules(module: str, is_package: bool, tree: ast.AST) -> list[tuple[int, str]]:
    """Return (line, absolute dotted module) for every import, including function-local ones."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:  # resolve a relative import against the importing module
                pkg = module.split(".") if is_package else module.split(".")[:-1]
                pkg = pkg[: len(pkg) - (node.level - 1)]
                base = ".".join(pkg + ([node.module] if node.module else []))
            found.append((node.lineno, base))
            # ``from app.infrastructure import x`` may pull in the submodule app.infrastructure.x
            found.extend((node.lineno, f"{base}.{alias.name}") for alias in node.names)
    return found


def _is_under(target: str, package: str) -> bool:
    return target == package or target.startswith(package + ".")


def check_source(module: str, source: str, is_package: bool = False) -> list[str]:
    """Return human-readable violations for one module's source."""
    violations: list[str] = []
    layer = _layer(module)
    tree = ast.parse(source)
    for line, target in _imported_modules(module, is_package, tree):
        if _is_under(target, "app.infrastructure") and layer != "infrastructure" and module not in COMPOSITION_ROOT:
            violations.append(f"{module}:{line} imports {target} (rule 5: only the composition root may import infrastructure)")
            continue
        if layer in FORBID_DRIVERS_IN and any(_is_under(target, lib) for lib in DRIVER_LIBRARIES):
            violations.append(f"{module}:{line} imports {target} (rule 2: driver libraries belong to infrastructure)")
            continue
        if layer is None or not _is_under(target, "app") or target == "app":
            continue
        allowed = ALLOWED_APP_IMPORTS[layer]
        if not any(_is_under(target, pkg) for pkg in allowed):
            violations.append(f"{module}:{line} imports {target} (layer '{layer}' may only import {sorted(allowed)})")
    return violations


def _all_violations() -> list[str]:
    violations: list[str] = []
    for path in sorted(APP_DIR.rglob("*.py")):
        module = _module_name(path)
        source = path.read_text(encoding="utf-8")
        violations.extend(check_source(module, source, is_package=path.name == "__init__.py"))
    return violations


def test_layer_dependency_rules_hold() -> None:
    violations = _all_violations()
    assert not violations, "Architecture violations:\n" + "\n".join(violations)


@pytest.mark.parametrize(
    ("module", "source"),
    [
        ("app.domain.ports.x", "from app.application.services.ocr_search_service import OCRSearchService"),
        ("app.application.services.x", "from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore"),
        ("app.application.services.x", "def f():\n    from app.infrastructure import embedding"),
        ("app.application.services.x", "from app.handler.router import router"),
        ("app.application.services.x", "import pymongo"),
        ("app.infrastructure.qdrant.x", "from app.application.services.ocr_search_service import OCRSearchService"),
        ("app.handler.x", "from app.infrastructure.mongodb.mongo_repository import MongoMetadataRepository"),
        ("app.handler.x", "from ..infrastructure.mongodb import mongo_repository"),
        ("app.other", "from app.infrastructure.embedding.encoders import get_encoder"),
    ],
)
def test_checker_flags_forbidden_imports(module: str, source: str) -> None:
    """Guards the checker itself: each deliberately wrong import must be reported."""
    assert check_source(module, source)


@pytest.mark.parametrize(
    ("module", "source"),
    [
        ("app.application.services.x", "from app.domain.ports.vector_store_port import VectorStorePort"),
        ("app.handler.x", "from app.container import Container"),
        ("app.infrastructure.qdrant.x", "from app.domain.ports.vector_store_port import VectorStorePort"),
        ("app.container", "from app.infrastructure.qdrant.qdrant_vector_store import QdrantVectorStore"),
    ],
)
def test_checker_accepts_allowed_imports(module: str, source: str) -> None:
    assert check_source(module, source) == []
