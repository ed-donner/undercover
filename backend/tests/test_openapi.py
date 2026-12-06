from backend.main import app


def test_every_operation_follows_the_api_rules():
    spec = app.openapi()
    schemas = spec["components"]["schemas"]
    operations = [op for path in spec["paths"].values() for op in path.values()]
    assert operations
    for operation in operations:
        assert operation["operationId"]
        description = operation["description"]
        assert description
        assert "\n" not in description.strip()
        for parameter in operation.get("parameters", []):
            assert parameter["required"], operation["operationId"]
        body = operation.get("requestBody")
        if body:
            ref = body["content"]["application/json"]["schema"]["$ref"]
            schema = schemas[ref.rsplit("/", 1)[1]]
            assert set(schema["required"]) == set(schema["properties"]), ref
