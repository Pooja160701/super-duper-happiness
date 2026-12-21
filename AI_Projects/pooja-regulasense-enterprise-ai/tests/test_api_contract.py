from regulasense.main import app


def test_openapi_contract_has_expected_routes():
    schema = app.openapi()
    paths = schema["paths"]
    assert "/v1/documents" in paths
    assert "/v1/search" in paths
    assert "/v1/documents/{document_id}/compare" in paths
    assert "/v1/documents/{document_id}/content" in paths
    assert "/v1/answers" in paths
    assert "/v1/approvals/{approval_id}/decision" in paths
