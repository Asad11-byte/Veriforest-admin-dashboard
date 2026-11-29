def test_export_csv(client):
    res = client.get("/api/v1/admin/export")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    body = res.text
    assert "species" in body.splitlines()[0]
    assert body.count("\n") >= 3  # header + 3 rows


def test_export_geojson(client):
    res = client.get("/api/v1/admin/export", params={"format": "geojson"})
    assert res.status_code == 200
    data = res.json()
    assert data["type"] == "FeatureCollection"
    assert len(data["features"]) == 3
