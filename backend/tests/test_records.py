def test_list_records_returns_seeded_data(client):
    res = client.get("/api/v1/admin/records")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 3
    assert len(body["items"]) == 3


def test_list_records_filters_by_species(client):
    res = client.get("/api/v1/admin/records", params={"species": "kikar"})
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 1
    assert body["items"][0]["species"] == "kikar"


def test_list_records_filters_by_flagged(client):
    res = client.get("/api/v1/admin/records", params={"flagged": True})
    body = res.json()
    assert body["total"] == 1
    assert body["items"][0]["flag_reason"] == "low_confidence"


def test_pagination(client):
    res = client.get("/api/v1/admin/records", params={"page": 1, "page_size": 2})
    body = res.json()
    assert len(body["items"]) == 2
    assert body["total"] == 3


def test_get_record_detail(client, fake_provider):
    any_id = next(iter(fake_provider._records))
    res = client.get(f"/api/v1/admin/records/{any_id}")
    assert res.status_code == 200
    assert res.json()["id"] == any_id


def test_get_record_not_found(client):
    res = client.get("/api/v1/admin/records/does-not-exist")
    assert res.status_code == 404


def test_correct_species(client, fake_provider):
    any_id = next(iter(fake_provider._records))
    res = client.patch(
        f"/api/v1/admin/records/{any_id}",
        json={"species": "kikar", "correction_note": "misclassified as mango"},
    )
    assert res.status_code == 200
    assert res.json()["species"] == "kikar"


def test_soft_delete(client, fake_provider):
    any_id = next(iter(fake_provider._records))
    res = client.delete(f"/api/v1/admin/records/{any_id}")
    assert res.status_code == 204
    # deleted record should no longer show up in list or detail
    assert client.get(f"/api/v1/admin/records/{any_id}").status_code == 404
    assert client.get("/api/v1/admin/records").json()["total"] == 2


def test_non_admin_gets_403(client_non_admin):
    res = client_non_admin.get("/api/v1/admin/records")
    assert res.status_code == 403
