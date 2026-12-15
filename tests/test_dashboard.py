import pytest
from data.fetch import DATA, ROOT
from streamlit.testing.v1 import AppTest


@pytest.mark.skipif(not (DATA / "CURRENT").exists(), reason="需要真实快照")
def test_dashboard():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    assert not app.exception and not app.error
    assert len(app.metric) == 4 and len(app.get("plotly_chart")) == 2
    assert app.metric[0].value == "1.87%"
    assert "1.87" in app.code[0].value
    app.sidebar.selectbox[0].select(2023).run()
    assert not app.exception and app.metric[0].value == "2.15%"
    assert not app.sidebar.radio
    app.text_input[0].input("2025年净息差").run()
    assert not app.exception and any("1.87%" in m.value for m in app.markdown)
