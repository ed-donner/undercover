from backend.main import app

SCHEMA = app.openapi()
OPERATIONS = {
    operation["operationId"]: (path, operation)
    for path, operations in SCHEMA["paths"].items()
    for operation in operations.values()
}


def test_every_operation_is_under_api_with_its_id_and_a_one_line_docstring():
    assert sorted(OPERATIONS) == [
        "add_step",
        "decide_claim",
        "finish_run",
        "get_claim",
        "get_claim_history",
        "get_contents",
        "get_current_run",
        "get_instructions",
        "get_policy",
        "health",
        "list_claims",
        "list_handlers",
        "list_steps",
        "pay_claim",
        "read_section",
        "release_claim",
        "sign_off_claim",
        "start_claim",
        "start_run",
        "update_todos",
    ]
    for operation_id, (path, operation) in OPERATIONS.items():
        assert path.startswith("/api/"), operation_id
        assert operation["description"], operation_id
        assert "\n" not in operation["description"].strip(), operation_id


def test_no_operation_has_optional_inputs():
    for operation_id, (_, operation) in OPERATIONS.items():
        for parameter in operation.get("parameters", []):
            assert parameter["required"], (operation_id, parameter["name"])
        body = operation.get("requestBody")
        if body:
            assert body["required"], operation_id
            name = body["content"]["application/json"]["schema"]["$ref"]
            model = SCHEMA["components"]["schemas"][name.split("/")[-1]]
            assert set(model["required"]) == set(model["properties"]), operation_id
