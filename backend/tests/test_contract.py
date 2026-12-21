from fastapi.routing import APIRoute

from backend.main import app

ROUTES = [route for route in app.routes if isinstance(route, APIRoute)]
SCHEMA = app.openapi()


def test_every_operation_has_an_id_and_a_one_line_docstring():
    for route in ROUTES:
        assert route.operation_id, route.path
        assert route.description, route.path
        assert "\n" not in route.description.strip(), route.path


def test_no_operation_has_optional_inputs():
    for path, operations in SCHEMA["paths"].items():
        for operation in operations.values():
            for parameter in operation.get("parameters", []):
                assert parameter["required"], (path, parameter["name"])
            body = operation.get("requestBody")
            if body:
                assert body["required"], path
                name = body["content"]["application/json"]["schema"]["$ref"]
                model = SCHEMA["components"]["schemas"][name.split("/")[-1]]
                assert set(model["required"]) == set(model["properties"]), path
