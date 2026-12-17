from backend.main import app

METHODS = {"get", "post", "put", "patch", "delete"}


def operations():
    for path, item in app.openapi()["paths"].items():
        for method, operation in item.items():
            if method in METHODS:
                yield path, operation


def test_every_operation_has_an_id_and_a_one_line_docstring():
    for path, operation in operations():
        assert operation["operationId"], path
        description = operation["description"]
        assert description, path
        assert "\n" not in description.strip(), path


def test_no_operation_has_optional_inputs():
    schemas = app.openapi()["components"]["schemas"]
    for path, operation in operations():
        for parameter in operation.get("parameters", []):
            assert parameter["required"], (path, parameter["name"])
        body = operation.get("requestBody")
        if body:
            assert body["required"], path
            ref = body["content"]["application/json"]["schema"]["$ref"]
            schema = schemas[ref.rsplit("/", 1)[1]]
            assert set(schema["required"]) == set(schema["properties"]), path
