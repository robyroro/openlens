from fastapi.testclient import TestClient


def test_health_and_collectors(client: TestClient) -> None:
    assert client.get("/api/health").json()["status"] == "ok"
    names = {item["name"] for item in client.get("/api/collectors").json()}
    assert {"demo", "dns", "rdap", "certificates"} <= names


def test_case_lifecycle_and_validation(client: TestClient) -> None:
    response = client.post(
        "/api/cases",
        json={
            "title": "Acme exposure review",
            "description": "Public-data-only review",
            "tags": ["Research", "research"],
            "seeds": [{"kind": "domain", "value": "Example.COM."}],
        },
    )
    assert response.status_code == 201
    case = response.json()
    assert case["seeds"][0]["normalized_value"] == "example.com"
    assert case["tags"] == ["research"]

    assert client.get(f"/api/cases/{case['id']}").json()["title"] == "Acme exposure review"
    duplicate = client.post(
        f"/api/cases/{case['id']}/seeds", json={"kind": "domain", "value": "example.com"}
    )
    assert duplicate.status_code == 409

    invalid = client.post(
        f"/api/cases/{case['id']}/seeds", json={"kind": "url", "value": "file:///etc/passwd"}
    )
    assert invalid.status_code == 422


def test_empty_graph_and_exports(client: TestClient) -> None:
    case = client.post("/api/cases", json={"title": "Empty case"}).json()
    graph = client.get(f"/api/cases/{case['id']}/graph")
    assert graph.json() == {"entities": [], "relations": []}

    exported = client.get(f"/api/cases/{case['id']}/export.json")
    assert exported.status_code == 200
    assert exported.json()["format"] == "openlens.case.v1"
