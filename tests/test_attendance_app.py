"""Signed synthetic integration and actual Streamlit widget interactions."""
from datetime import date, timedelta
from pathlib import Path
import json

import duckdb
import pytest
from streamlit.testing.v1 import AppTest

from src.attendance_demo import provision_attendance_demo
from src.metric_governance import Denied

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def attendance_demo(tmp_path_factory):
    return provision_attendance_demo(tmp_path_factory.mktemp('pq06-synthetic'))


def test_signed_demo_full_gate_and_independent_fact_totals(attendance_demo):
    service,caller=attendance_demo
    product=service.query(caller)
    with duckdb.connect(str(service._gate._database),read_only=True) as con:
        report=json.loads(con.execute('SELECT report_json FROM dq.dq_runs ORDER BY finished_at DESC LIMIT 1').fetchone()[0])
        assert report['counts']==dict(PASS=14,FAIL=0,ERROR=0,NOT_EVALUATED=0)
        raw=con.execute('SELECT sum(present_days),sum(half_days_unpaid),sum(scheduled_days),sum(late_arrivals),sum(overtime_hours) FROM dw.fact_attendance_monthly').fetchone()
        leave=con.execute("SELECT sum(days) FROM dw.fact_leave WHERE status='Approved'").fetchone()[0]
    total=product['totals']
    assert total['attendance_rate']==(raw[0]+raw[1]/2)/raw[2]
    assert total['late_rate']==raw[3]/raw[0]
    assert total['late_arrivals']==raw[3] and total['overtime_hours']==raw[4] and total['leave_days']==leave
    assert len(product['monthly'])==9 and len(product['departmental'])==2


def test_demo_unauthenticated_and_invalid_filters(attendance_demo):
    service,caller=attendance_demo
    with pytest.raises(Denied,match='UNAUTHENTICATED'):service.query(object())
    with pytest.raises(Denied,match='UNAUTHORIZED_SCOPE'):service.query(caller,departments=['D00'])
    with pytest.raises(Denied,match='INVALID_PERIOD'):service.query(caller,start=date(2026,9,1),end=date(2026,1,1))


def test_synthetic_service_does_not_ignore_stale_full_gate(attendance_demo):
    service,caller=attendance_demo
    clock=service._gate._clock
    try:
        service._gate._clock=lambda:clock()+timedelta(days=2)
        with pytest.raises(Denied):service.query(caller)
    finally:service._gate._clock=clock


def test_demo_code_tampering_fails_closed(attendance_demo,monkeypatch):
    service,caller=attendance_demo
    monkeypatch.setattr(service,'_code','changed')
    with pytest.raises(Denied,match='CODE_CHANGED'):service.query(caller)


def test_real_navigation_synthetic_filters_and_empty_selection(attendance_demo,monkeypatch):
    # Patch only the host factory: the page still uses the actual signed gate,
    # actual reporting adapter, real official SQL and full-product privacy proof.
    monkeypatch.setattr('src.attendance_demo.provision_attendance_demo',lambda:attendance_demo)
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=180).run()
    app.switch_page('pages/3_Attendance_and_leave.py').run()
    app.radio(key='pq06_mode').set_value('Synthetic Demonstration').run()
    assert not app.exception
    assert len(app.metric)==5 and len(app.get('plotly_chart'))==8
    assert len([r for r in app.markdown if 'percentage points versus' in r.value])==3
    assert any('Regional holiday applicability is not available' in r.value for r in app.info)
    baseline=[r.value for r in app.metric]
    app.multiselect(key='pq06_departments').set_value(['D01']).run()
    assert not app.exception and [r.value for r in app.metric]!=baseline
    app.selectbox(key='pq06_from').set_value('Sep 2026').run()
    assert not app.exception
    assert any('0 comparable findings' in r.value for r in app.info)
    app.multiselect(key='pq06_departments').set_value([]).run()
    assert not app.metric and not app.get('plotly_chart')
    app.radio(key='pq06_mode').set_value('Cleaned Company Data').run()
    assert not app.exception and not app.metric and not app.get('plotly_chart')


def test_company_page_never_returns_data_without_host_authentication(monkeypatch):
    monkeypatch.delenv('PULSEIQ_LOCAL_OWNER',raising=False)
    monkeypatch.delenv('PULSEIQ_OWNER_TOKEN',raising=False)
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=180).run()
    app.switch_page('pages/3_Attendance_and_leave.py').run()
    assert not app.exception and not app.metric and not app.get('plotly_chart')
    assert any('company host' in r.value for r in app.warning)
