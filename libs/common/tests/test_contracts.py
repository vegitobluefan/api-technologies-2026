"""Gateway и внутренние REST-сервисы должны описывать одну форму данных."""
from pathlib import Path
import unittest

import yaml


CONTRACTS = Path(__file__).resolve().parents[3] / "contracts"


def load(service):
    return yaml.safe_load((CONTRACTS / service / "openapi.yaml").read_text(encoding="utf-8"))


def shape(value):
    """Пояснения и примеры могут различаться между внутренним и публичным API."""
    if isinstance(value, dict):
        return {key: shape(item) for key, item in value.items()
                if key not in {"description", "example", "examples", "summary"}}
    if isinstance(value, list):
        return [shape(item) for item in value]
    return value


class ContractTests(unittest.TestCase):
    def test_gateway_matches_internal_rest_contracts(self):
        gateway = load("api-gateway")
        exposed = set()
        for service in ("client-info-service", "group-companies-service", "scoring-service"):
            internal = load(service)
            for path, methods in internal["paths"].items():
                with self.subTest(service=service, path=path):
                    self.assertNotIn(path, exposed)
                    exposed.add(path)
                    endpoint = gateway["paths"][path]["get"]
                    self.assertEqual(shape(methods["get"]["parameters"]), shape(endpoint["parameters"]))
                    responses = methods["get"]["responses"]
                    # Gateway сам проверяет токен и ограничивает время ожидания.
                    self.assertEqual(set(endpoint["responses"]), set(responses) | {"401", "504"})
                    for status, response in responses.items():
                        self.assertEqual(shape(response), shape(endpoint["responses"][status]))
            for kind in ("schemas", "parameters", "headers", "responses"):
                for key, component in internal["components"][kind].items():
                    with self.subTest(service=service, kind=kind, key=key):
                        self.assertEqual(shape(component), shape(gateway["components"][kind][key]))
        self.assertEqual(exposed, set(gateway["paths"]))
