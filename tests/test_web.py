def test_web_interface_and_assets_are_served(client):
    page = client.get("/")
    stylesheet = client.get("/static/styles.css")
    script = client.get("/static/app.js")

    assert page.status_code == 200
    assert 'name="viewport"' in page.text
    assert "inventory" in page.text
    assert stylesheet.status_code == 200
    assert "prefers-reduced-motion" in stylesheet.text
    assert script.status_code == 200
    assert "function loadData()" in script.text
