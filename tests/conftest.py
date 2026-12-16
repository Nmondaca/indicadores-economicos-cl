import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixture_json():
    def _cargar(nombre: str) -> dict:
        return json.loads((FIXTURES / nombre).read_text(encoding="utf-8"))

    return _cargar


@pytest.fixture(autouse=True)
def sin_esperas(monkeypatch):
    """Los reintentos no esperan durante los tests."""
    monkeypatch.setattr("include.extractors.http.time.sleep", lambda _: None)
