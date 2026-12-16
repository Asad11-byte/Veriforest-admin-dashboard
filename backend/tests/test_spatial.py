from datetime import datetime, timezone


def test_boundary_validation_flags_out_of_bounds_and_low_confidence(client):
    boundary = client.post(
        "/api/v1/admin/boundaries",
        json={
            "name": "North plot",
            "geojson": {
                "type": "Polygon",
                "coordinates": [[
                    [74.30, 31.50],
                    [74.40, 31.50],
                    [74.40, 31.60],
                    [74.30, 31.60],
                    [74.30, 31.50],
                ]],
            },
        },
    )
    assert boundary.status_code == 201
    assert boundary.json()["name"] == "North plot"

    synced = client.post(
        "/api/v1/sync",
        json={
            "records": [
                {
                    "species": "kikar",
                    "confidence": 45,
                    "latitude": 32.0,
                    "longitude": 75.0,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            ]
        },
    )
    assert synced.status_code == 200
    record = client.get("/api/v1/admin/records", params={"flagged": True}).json()["items"][0]
    assert record["flag_reason"] == "low_confidence,out_of_boundary"


def test_spatial_clusters_endpoint_returns_clusters(client):
    response = client.get("/api/v1/admin/spatial/clusters", params={"radius_m": 1000})
    assert response.status_code == 200
    assert any(cluster["count"] > 1 for cluster in response.json())


def test_invalid_boundary_geometry_type_is_rejected(client):
    response = client.post(
        "/api/v1/admin/boundaries",
        json={
            "name": "point is not a polygon",
            "geojson": {"type": "Point", "coordinates": [74.3, 31.5]},
        },
    )
    assert response.status_code == 422


def test_admin_can_deactivate_boundary(client):
    created = client.post(
        "/api/v1/admin/boundaries",
        json={
            "name": "Temporary plot",
            "geojson": {
                "type": "Polygon",
                "coordinates": [[
                    [74.30, 31.50],
                    [74.40, 31.50],
                    [74.40, 31.60],
                    [74.30, 31.60],
                    [74.30, 31.50],
                ]],
            },
        },
    )
    boundary_id = created.json()["id"]
    updated = client.patch(
        f"/api/v1/admin/boundaries/{boundary_id}",
        json={"active": False},
    )
    assert updated.status_code == 200
    assert updated.json()["active"] is False
