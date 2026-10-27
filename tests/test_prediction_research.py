"""Independent mathematical and temporal checks for restricted research only."""
from copy import deepcopy
from datetime import date
import json
from pathlib import Path

import duckdb
import numpy as np
import pytest
from scipy.special import expit

from src.prediction_research import (
    snapshots, anniversary, fit_encoder, encode, loss_gradient, fit_logit,
    metrics, bootstrap, attrition_research, attendance_measurements,
    fit_statistical_reference, statistical_screen, PROTOCOL,
)
from src.reporting_remediation import rows

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def employment():
    parent=ROOT/'data/remediation'
    generation=json.loads((parent/'latest.json').read_text())['generation']
    with duckdb.connect(str(parent/generation/'company.duckdb'),read_only=True) as c:
        return rows(c,'SELECT * FROM reporting.dim_employee')


@pytest.fixture(scope='module')
def study(employment):
    return attrition_research(employment,date(2026,9,30),replicates=100)


def test_label_boundaries_censoring_and_unique_identity(employment):
    observed=snapshots(employment,[date(2025,9,30)],date(2026,9,30))
    assert len(observed)==len({r['employee_id'] for r in observed})==394
    identity={e['employee_id']:e for e in employment}
    for r in observed:
        end=identity[r['employee_id']]['exit_date']
        assert r['observed_exit_12m']==int(end is not None and date(2025,9,30)<end<=date(2026,9,30))
    censored=snapshots(employment,[date(2026,9,30)],date(2026,9,30))
    assert len(censored)==441 and all(r['observed_exit_12m'] is None for r in censored)
    assert anniversary(date(2024,2,29))==date(2025,2,28)
    with pytest.raises(ValueError,match='cutoff'):snapshots(employment,[date(2026,10,1)],date(2026,9,30))
    with pytest.raises(ValueError,match='Ambiguous'):snapshots(employment+employment,[date(2025,9,30)],date(2026,9,30))


def test_no_future_or_identity_fields_enter_design_matrix(employment):
    source=snapshots(employment,[date(2020,9,30)],date(2026,9,30))
    encoder=fit_encoder(source,('employment_type','department_id','work_mode'))
    before=deepcopy(encoder);matrix,names=encode(source,encoder)
    assert all(name.split('=')[0] in {'intercept','tenure_years','job_level','employment_type','department_id','work_mode'} for name in names)
    changed=deepcopy(source)
    for r in changed:r.update(employee_id='unused',observed_exit_12m=99,job_level=999,department_id='UNSEEN')
    second,_=encode(changed,encoder)
    assert encoder==before and matrix.shape==second.shape
    assert np.all(second[:,[i for i,n in enumerate(names) if n.startswith('department_id=')]]==0)


def test_analytic_gradient_matches_independent_finite_differences():
    x=np.array([[1.,-2.],[1.,.5],[1.,3.]])
    y=np.array([0,1,1]);beta=np.array([.3,-.2]);ridge=2.
    _,gradient=loss_gradient(beta,x,y,ridge)
    empirical=[]
    for i in range(2):
        delta=np.eye(2)[i]*1e-6
        empirical.append((loss_gradient(beta+delta,x,y,ridge)[0]-loss_gradient(beta-delta,x,y,ridge)[0])/2e-6)
    assert np.allclose(gradient,empirical,rtol=1e-6,atol=1e-7)


def test_fitted_intercept_matches_closed_form_prevalence():
    y=np.array([0,0,1]);beta=fit_logit(np.ones((3,1)),y,10.)
    assert expit(beta[0])==pytest.approx(1/3,abs=1e-6)
    with pytest.raises(ValueError,match='both'):fit_logit(np.ones((3,1)),np.zeros(3),1.)


def test_rank_metrics_handle_ties_without_order_bias():
    y=np.array([1,0,1,0]);p=np.array([.9,.9,.1,.1])
    r=metrics(y,p)
    assert r['roc_auc']==.5 and r['average_precision']==.5
    assert r['brier']==pytest.approx(.41)
    assert metrics(y[::-1],p[::-1])==r
    assert metrics([0,1],[.1,.9])['roc_auc']==1


@pytest.mark.parametrize('y,p',[([0,1],[.1,float('nan')]),([0,1],[.1,1.1]),([0,2],[.1,.2]),([.5,1],[.1,.2])])
def test_invalid_evaluation_values_are_rejected(y,p):
    with pytest.raises(ValueError):metrics(y,p)


def test_employee_bootstrap_preserves_repeated_observations():
    y=np.array([0,1,0,1]);p=np.array([.1,.9,.2,.8])
    r=bootstrap(y,p,.5,['a','a','b','b'],100,7)
    assert r['employee_units']==2 and r['valid_replicates']==100
    assert r['roc_auc_95']==[1.,1.]
    assert r==bootstrap(y,p,.5,['a','a','b','b'],100,7)


def test_model_protocol_and_round_trip_predictions(study,employment):
    model,report,predictions=study
    parts=report['split_counts']
    assert parts['train']['last_outcome_end']<parts['validation']['first_as_of']
    assert parts['validation']['last_outcome_end']<parts['test']['first_as_of']
    assert report['test']['rows']==394 and report['test']['exits']==50
    loaded=json.loads(json.dumps(model))
    records=snapshots(employment,[date(2025,9,30)],date(2026,9,30))
    x,_=encode(records,loaded['encoder'])
    expected=expit(x@np.array(loaded['coefficients']))
    assert np.allclose(expected,[r['research_probability'] for r in predictions],atol=0,rtol=0)
    assert not model['deployment_approved']


def test_holdout_outcomes_cannot_select_or_change_fitted_model(study,employment):
    altered=deepcopy(employment)
    for e in altered:
        if e['exit_date'] and date(2025,10,1)<=e['exit_date']<=date(2026,9,30) and int(e['employee_id'].split('-')[-1])%2==0:
            e['exit_date']=date(2027,1,1)
    model,report,_=attrition_research(altered,date(2026,9,30),replicates=100)
    assert model==study[0]
    assert report['test']['exits']!=study[1]['test']['exits']


def test_incomplete_followup_cannot_train_a_model(employment):
    with pytest.raises(ValueError,match='outcome windows'):attrition_research(employment,date(2026,8,31),replicates=100)


def measurement(period,value,person='person'):
    return dict(employee_id=person,record_id=person,department_id='D',period=period,measurements={'late_rate':value})


def test_statistical_reference_is_frozen_before_monitoring():
    training=[measurement(date(2026,3,31),i/100,str(i%5)) for i in range(30)]
    monitoring=[measurement(date(2026,4,30),10.)]
    before=fit_statistical_reference(training,date(2026,3,31))
    assert before==fit_statistical_reference(training+monitoring,date(2026,3,31))
    scored=statistical_screen(training+monitoring,date(2026,3,31),before)
    assert len(scored)==1 and scored[0]['statistical_flag'] is True
    # Independent Q1/Q3 calculation for this evenly spaced reference sample.
    assert scored[0]['upper_fence']==pytest.approx(.2175+3*(.2175-.0725))


@pytest.mark.parametrize('population',[1,4,5])
def test_degenerate_or_small_reference_groups_abstain(population):
    source=[measurement(date(2026,3,31),1.,str(i%population)) for i in range(30)]
    assert fit_statistical_reference(source,date(2026,3,31))=={}
    result=statistical_screen([measurement(date(2026,4,30),2.)],date(2026,3,31),{})
    assert result[0]['statistical_flag'] is None


def test_missing_denominators_and_unresolved_sources_are_not_invented():
    base=dict(employee_id='a',attendance_fact_id='a',department_id='D',period_end_date=date(2026,1,31),
        scheduled_days=0,present_days=0,half_days_unpaid=0,late_arrivals=0,overtime_hours=0,_wh_reference_status='RESOLVED')
    r=attendance_measurements([base])[0]['measurements']
    assert r['absence_share'] is None and r['late_rate'] is None and r['overtime_hours']==0
    assert attendance_measurements([dict(base,_wh_reference_status='UNRESOLVED')])==[]
