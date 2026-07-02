def test_create_and_list_notes(client):
    payload = {"title": "Test", "content": "Hello world"}
    r = client.post("/notes/", json=payload)
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["title"] == "Test"

    r = client.get("/notes/")
    assert r.status_code == 200
    items = r.json()
    assert len(items) >= 1

    r = client.get("/notes/search/")
    assert r.status_code == 200

    r = client.get("/notes/search/", params={"q": "Hello"})
    assert r.status_code == 200
    items = r.json()
    assert len(items) >= 1


def test_update_note(client):
    create_response = client.post("/notes/", json={"title": "Original", "content": "Draft"})
    assert create_response.status_code == 201, create_response.text
    note_id = create_response.json()["id"]

    update_response = client.put(
        f"/notes/{note_id}",
        json={"title": "Updated", "content": "Final content"},
    )

    assert update_response.status_code == 200, update_response.text
    data = update_response.json()
    assert data == {"id": note_id, "title": "Updated", "content": "Final content"}

    get_response = client.get(f"/notes/{note_id}")
    assert get_response.status_code == 200
    assert get_response.json()["title"] == "Updated"


def test_delete_note(client):
    create_response = client.post("/notes/", json={"title": "Delete me", "content": "Temporary"})
    assert create_response.status_code == 201, create_response.text
    note_id = create_response.json()["id"]

    delete_response = client.delete(f"/notes/{note_id}")

    assert delete_response.status_code == 204, delete_response.text
    assert delete_response.content == b""

    get_response = client.get(f"/notes/{note_id}")
    assert get_response.status_code == 404


def test_update_missing_note_returns_404(client):
    response = client.put("/notes/999", json={"title": "Missing", "content": "No note"})

    assert response.status_code == 404
    assert response.json()["detail"] == "Note not found"


def test_delete_missing_note_returns_404(client):
    response = client.delete("/notes/999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Note not found"


def test_note_create_validation_errors(client):
    response = client.post("/notes/", json={"title": "   ", "content": "Valid content"})
    assert response.status_code == 422

    response = client.post("/notes/", json={"title": "x" * 201, "content": "Valid content"})
    assert response.status_code == 422

    response = client.post("/notes/", json={"title": "Valid title", "content": ""})
    assert response.status_code == 422


def test_note_update_validation_errors(client):
    create_response = client.post("/notes/", json={"title": "Valid", "content": "Valid content"})
    assert create_response.status_code == 201, create_response.text
    note_id = create_response.json()["id"]

    response = client.put(f"/notes/{note_id}", json={"title": "", "content": "Valid content"})
    assert response.status_code == 422

    response = client.put(
        f"/notes/{note_id}", json={"title": "Valid title", "content": "x" * 10001}
    )
    assert response.status_code == 422
