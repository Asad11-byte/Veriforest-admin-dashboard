def test_stats_totals_and_breakdown(client):
    res = client.get("/api/v1/admin/stats")
    assert res.status_code == 200
    body = res.json()
    assert body["total_records"] == 3
    assert body["flagged_records"] == 1
    species = {s["species"]: s["count"] for s in body["species_breakdown"]}
    assert species == {"kikar": 1, "mango": 1, "other": 1}
    assert len(body["trend"]) == 3  # 3 distinct days seeded
    assert body["unique_sites"] == 3
