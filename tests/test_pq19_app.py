from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_public_home_shows_shared_freshness_statement():
    root = Path(__file__).resolve().parents[1]
    app = AppTest.from_file(str(root / "public_app" / "pages" / "home.py"), default_timeout=20).run()
    text = " ".join([x.value for x in app.caption])
    assert "Data cutoff:" in text
    assert "Last refreshed:" in text
    assert "Refreshes:" in text


def test_public_lineage_page_renders_five_metric_diagrams_and_api_link():
    root = Path(__file__).resolve().parents[1]
    app = AppTest.from_file(str(root / "public_app" / "pages" / "lineage_api.py"), default_timeout=30).run()
    assert not app.exception
    assert len(app.expander) == 7
    assert "M18" in " ".join(item.label for item in app.expander)
    assert {item.label for item in app.expander[-2:]} == {
        "API guide",
        "Deployment steps",
    }
    rendered = " ".join(item.value for item in app.markdown)
    assert "https://pulseiq-9byx.onrender.com/metrics" in rendered
    assert "https://pulseiq-9byx.onrender.com/docs" in rendered
    assert "The API publishes these measures" in rendered
    assert "Select the branch approved for this service" in rendered
    assert any("Data cutoff:" in item.value and "Refreshes:" in item.value for item in app.caption)
