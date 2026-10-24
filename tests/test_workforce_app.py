"""Entry point, navigation, dataset boundary and real widget interactions."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]


def test_streamlit_start_filters_empty_selection_and_official_block():
    # Runs the real application and its fresh real-quality synthetic resource.
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=180).run()
    app.radio[0].set_value('Synthetic Demonstration').run()
    assert not app.exception
    assert len(app.metric)==4
    assert app.metric[0].value=='345'
    assert len(app.get('plotly_chart'))==6
    app.multiselect(key='departments').set_value(['D01']).run()
    assert not app.exception
    assert app.metric[0].value=='140'
    app.selectbox(key='from_month').set_value(app.selectbox(key='from_month').options[-1]).run()
    assert not app.exception
    assert app.metric[2].value=='10'
    app.multiselect(key='departments').set_value([]).run()
    assert not app.metric
    assert any('Select at least one' in x.value for x in app.info)
    app.radio[0].set_value('Cleaned Company Data').run()
    assert not app.exception
    assert not app.metric and not app.get('plotly_chart')
    assert not app.warning  # Engineering status is documented off the executive page.


def test_methodology_page_navigation():
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=180).run()
    app.switch_page('pages/2_Data_and_definitions.py').run()
    assert not app.exception
    assert app.title[0].value=='Data & definitions'
    assert not app.metric
