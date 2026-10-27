"""Host-only retrospective research; never a company reporting approval.

Run ``python -B -m src.prediction_research``. Original sources, reporting
generations, freshness rules and disclosure history are opened read-only.
Restricted artifacts are written to a new directory under ignored runtime logs.
"""
import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
from uuid import uuid4

import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import rankdata

from .etl import ROOT
from .reporting_integrity import sha, verify
from .reporting_remediation import rows

VERSION = 'pulseiq-research-logit-1.0.0'
NUMERIC = ('tenure_years', 'job_level')
CATEGORICAL = ('employment_type', 'department_id', 'work_mode')
PROTOCOL = dict(train_years=[2020, 2021], validation_years=[2023], test_years=[2025],
                ridge_penalties=[1., 10., 100.], seed=604, bootstrap_replicates=1000,
                target='Any recorded company exit in (as_of_date, as_of_date + 12 months]',
                acceptance='Validation and test Brier improve over training-prevalence baseline; '
                '95% employee-bootstrap lower bounds for test Brier improvement > 0 and ROC AUC > 0.5')


def anniversary(day):
    """Twelve calendar months, including the leap-day boundary convention."""
    try:
        return day.replace(year=day.year + 1)
    except ValueError:
        return day.replace(year=day.year + 1, day=28)


def snapshots(employees, dates, cutoff):
    output = []
    for day in dates:
        if day > cutoff:
            raise ValueError('Feature date exceeds verified observation cutoff')
        seen = set()
        for e in employees:
            if not (e['valid_from'] <= day <= e['valid_to'] and e['hire_date'] <= day
                    and (e['exit_date'] is None or e['exit_date'] > day)):
                continue
            if e['employee_id'] in seen:
                raise ValueError('Ambiguous employee history at prediction date')
            seen.add(e['employee_id'])
            end = anniversary(day)
            output.append(dict(employee_id=e['employee_id'], employee_key=e['employee_key'],
                as_of_date=day, outcome_end=end, feature_version_from=e['valid_from'],
                tenure_years=(day-e['hire_date']).days/365.25, job_level=float(e['job_level']),
                **{f:e[f] for f in CATEGORICAL},
                observed_exit_12m=(int(e['exit_date'] is not None and day < e['exit_date'] <= end)
                                   if end <= cutoff else None)))
    return output


def fit_encoder(records, categories):
    values=np.array([[r[f] for f in NUMERIC] for r in records], dtype=float)
    if not np.isfinite(values).all():
        raise ValueError('Missing or non-finite training features')
    scales=values.std(axis=0);scales[scales==0]=1
    return dict(numeric=list(NUMERIC),mean=values.mean(axis=0).tolist(),scale=scales.tolist(),
                categories={f:sorted({r[f] for r in records}) for f in categories})


def encode(records, encoder):
    columns=[np.ones(len(records))]
    names=['intercept']
    for i,f in enumerate(encoder['numeric']):
        columns.append((np.array([r[f] for r in records])-encoder['mean'][i])/encoder['scale'][i]);names.append(f)
    for field,levels in encoder['categories'].items():
        for level in levels:
            columns.append(np.array([float(r[field]==level) for r in records]));names.append(field+'='+level)
    x=np.column_stack(columns)
    if not np.isfinite(x).all():raise ValueError('Non-finite encoded features')
    return x,names


def loss_gradient(beta, x, y, ridge):
    z=x@beta
    penalty=beta.copy();penalty[0]=0
    return (float(np.logaddexp(0,z).sum()-y@z+ridge*(penalty@penalty)/2),
            x.T@(expit(z)-y)+ridge*penalty)


def fit_logit(x, y, ridge):
    if len(set(y))!=2:raise ValueError('Training requires both observed outcome classes')
    if ridge<=0:raise ValueError('Positive regularization is required')
    initial=np.zeros(x.shape[1]);initial[0]=np.log(y.mean()/(1-y.mean()))
    result=minimize(loss_gradient,initial,args=(x,y,ridge),jac=True,method='L-BFGS-B',
                    options=dict(maxiter=2000,ftol=1e-12,gtol=1e-8))
    if not result.success or not np.isfinite(result.x).all():raise ValueError('Model optimization failed')
    return result.x


def metrics(y, probabilities):
    y=np.asarray(y);p=np.asarray(probabilities,dtype=float)
    if y.ndim!=1 or p.ndim!=1 or len(y)!=len(p) or not len(y) or not np.isfinite(p).all() or np.any((p<0)|(p>1)) or not np.isin(y,[0,1]).all():
        raise ValueError('Invalid evaluation input')
    positives=int(y.sum());negatives=len(y)-positives
    auc=(float((rankdata(p)[y==1].sum()-positives*(positives+1)/2)/(positives*negatives))
         if positives and negatives else None)
    # Group tied scores before calculating non-interpolated precision-recall area.
    order=np.argsort(-p,kind='stable');yy=y[order];pp=p[order]
    ends=np.flatnonzero(np.r_[pp[1:]!=pp[:-1],True]);tp=np.cumsum(yy)[ends]
    ap=float(np.sum(np.diff(np.r_[0,tp])/(positives or 1)*tp/(ends+1))) if positives else None
    bounded=np.clip(p,1e-15,1-1e-15)
    return dict(rows=len(y),exits=positives,prevalence=float(y.mean()),roc_auc=auc,
                average_precision=ap,brier=float(np.mean((p-y)**2)),
                log_loss=float(-np.mean(y*np.log(bounded)+(1-y)*np.log1p(-bounded))),
                mean_prediction=float(p.mean()))


def bootstrap(y, p, baseline, identities, replicates, seed):
    """Resample employees, preserving all observations of a selected employee."""
    groups=defaultdict(list)
    for i,identity in enumerate(identities):groups[identity].append(i)
    units=list(groups);rng=np.random.default_rng(seed);deltas=[];aucs=[]
    for _ in range(replicates):
        indices=[i for position in rng.integers(0,len(units),len(units)) for i in groups[units[position]]]
        yy=y[indices];prob=p[indices]
        result=metrics(yy,prob)
        if result['roc_auc'] is None:continue
        deltas.append(float(np.mean((baseline-yy)**2)-result['brier']));aucs.append(result['roc_auc'])
    if len(deltas)<replicates*.9:raise ValueError('Too few valid bootstrap replicates')
    return dict(employee_units=len(units),valid_replicates=len(deltas),
                brier_improvement_95=np.quantile(deltas,[.025,.975]).tolist(),
                roc_auc_95=np.quantile(aucs,[.025,.975]).tolist())


def attrition_research(employees, cutoff, replicates=1000):
    sets={key:snapshots(employees,[date(y,9,30) for y in PROTOCOL[key+'_years']],cutoff)
          for key in ['train','validation','test']}
    if any(not records or any(r['observed_exit_12m'] is None for r in records) for records in sets.values()):
        raise ValueError('Insufficient fully observed outcome windows')
    if not (max(r['outcome_end'] for r in sets['train'])<min(r['as_of_date'] for r in sets['validation'])
            and max(r['outcome_end'] for r in sets['validation'])<min(r['as_of_date'] for r in sets['test'])):
        raise ValueError('Outcome availability would leak future information')
    labels={key:np.array([r['observed_exit_12m'] for r in records]) for key,records in sets.items()}
    baseline=float(labels['train'].mean());candidates=[]
    for categories in [(),('employment_type',),CATEGORICAL]:
        encoder=fit_encoder(sets['train'],categories);x,names=encode(sets['train'],encoder)
        validation,_=encode(sets['validation'],encoder)
        for penalty in PROTOCOL['ridge_penalties']:
            beta=fit_logit(x,labels['train'],penalty)
            evaluation=metrics(labels['validation'],expit(validation@beta))
            candidates.append(dict(encoder=encoder,coefficients=beta.tolist(),feature_names=names,
                ridge=penalty,validation=evaluation))
    # Predeclared selection uses validation only. Test labels never select a model.
    selected=min(candidates,key=lambda m:(m['validation']['brier'],len(m['feature_names']),-m['ridge']))
    x,_=encode(sets['test'],selected['encoder']);p=expit(x@np.array(selected['coefficients']))
    test=metrics(labels['test'],p)
    interval=bootstrap(labels['test'],p,baseline,[r['employee_id'] for r in sets['test']],replicates,PROTOCOL['seed'])
    dummy={key:metrics(y,np.full(len(y),baseline)) for key,y in labels.items()}
    supported=(selected['validation']['brier']<dummy['validation']['brier'] and test['brier']<dummy['test']['brier']
               and interval['brier_improvement_95'][0]>0 and interval['roc_auc_95'][0]>.5)
    training_ids={r['employee_id'] for r in sets['train']}
    model=dict(version=VERSION,**selected,target=PROTOCOL['target'],training_prevalence=baseline,
               status='RETROSPECTIVE_RESEARCH_ONLY',deployment_approved=False)
    report=dict(protocol=dict(PROTOCOL,bootstrap_replicates=replicates),split_counts={key:dict(rows=len(records),distinct_employees=len({r['employee_id'] for r in records}),
        first_as_of=min(r['as_of_date'] for r in records),last_as_of=max(r['as_of_date'] for r in records),
        last_outcome_end=max(r['outcome_end'] for r in records),exits=int(labels[key].sum())) for key,records in sets.items()},
        candidate_validation=[dict(ridge=m['ridge'],features=m['feature_names'],metrics=m['validation']) for m in candidates],
        selected_features=selected['feature_names'],selected_ridge=selected['ridge'],validation=selected['validation'],
        test=test,dummy=dummy,bootstrap=interval,evidence_of_predictive_improvement=bool(supported),
        test_employees_seen_in_training=sum(r['employee_id'] in training_ids for r in sets['test']),
        target_excludes_voluntary_only_claim=True,
        limitations=['Retrospective source histories have no transaction-time ingestion history.',
                     'Temporal generalization within this supplied company; no external or prospective validation.',
                     'Attendance/payroll history starts April 2025 and cannot supply leakage-safe training features for these cohorts.',
                     'No identifier, exit date/status, current flag, validity end, demographics or supplied prediction is a feature.'])
    predictions=[dict(employee_id=r['employee_id'],as_of_date=r['as_of_date'],outcome_end=r['outcome_end'],
                      observed_exit_12m=r['observed_exit_12m'],research_probability=float(prob)) for r,prob in zip(sets['test'],p)]
    return model,report,predictions


def attendance_measurements(records):
    values=[]
    for r in records:
        if r['_wh_reference_status']!='RESOLVED':continue
        s,p,h,l,ot=(r[f] for f in ['scheduled_days','present_days','half_days_unpaid','late_arrivals','overtime_hours'])
        measurements=dict(absence_share=float(1-(p+h/2)/s) if s and p is not None and h is not None else None,
                          late_rate=float(l/p) if p and l is not None else None,
                          overtime_hours=float(ot) if ot is not None else None)
        values.append(dict(employee_id=r['employee_id'],record_id=r['attendance_fact_id'],
            department_id=r['department_id'],period=r['period_end_date'],measurements=measurements))
    return values


def fit_statistical_reference(records, boundary, minimum_people=5):
    groups=defaultdict(list)
    for r in records:
        if r['period']>boundary:continue
        for field,value in r['measurements'].items():
            if value is not None and np.isfinite(value):groups[r['department_id'],field].append((r['employee_id'],value))
    reference={}
    for key,values in groups.items():
        if len(values)<25 or len({identity for identity,_ in values})<minimum_people:continue
        q1,q3=np.quantile([v for _,v in values],[.25,.75]);iqr=float(q3-q1)
        if iqr<=0:continue  # Abstain for zero dispersion, rather than invent a threshold.
        reference[key]=dict(q1=float(q1),q3=float(q3),iqr=iqr,upper=float(q3+3*iqr),reference_rows=len(values),
                            reference_people=len({identity for identity,_ in values}))
    return reference


def statistical_screen(records, boundary, reference):
    output=[]
    for r in records:
        if r['period']<=boundary:continue
        for field,value in r['measurements'].items():
            rule=reference.get((r['department_id'],field))
            valid=rule is not None and value is not None and np.isfinite(value)
            output.append(dict(employee_id=r['employee_id'],record_id=r['record_id'],department_id=r['department_id'],
                period=r['period'],measure=field,value=value,
                status='EVALUATED' if valid else 'NO_USABLE_REFERENCE_OR_MEASUREMENT',
                statistical_flag=bool(value>rule['upper']) if valid else None,
                upper_fence=rule['upper'] if valid else None,
                distance_in_iqr=float((value-rule['q3'])/rule['iqr']) if valid else None))
    return output


def write_json(path,value):
    path.write_text(json.dumps(value,indent=2,default=str,allow_nan=False),encoding='utf-8')


def run(parent=ROOT/'data/remediation', output=ROOT/'data/logs/pq06_completion/research'):
    parent=Path(parent).resolve();generation=parent/json.loads((parent/'latest.json').read_text())['generation']
    receipt=verify(parent,generation);database=generation/'company.duckdb'
    destination=Path(output)/uuid4().hex;destination.mkdir(parents=True,exist_ok=False)
    write_json(destination/'protocol.json',PROTOCOL)  # Persist the plan before fitting.
    code_before=sha(Path(__file__))
    scored_at=datetime.now(timezone.utc)
    with duckdb.connect(str(database),read_only=True) as con:
        con.execute("SET TimeZone='UTC'")
        employees=rows(con,'SELECT * FROM reporting.dim_employee ORDER BY employee_key')
        cutoff=con.execute("SELECT max(month_end_date) FROM reporting.dim_date WHERE date_key IN(SELECT date_key FROM reporting.fact_headcount_monthly)").fetchone()[0]
        attendance_cutoff=con.execute('SELECT max(period_end_date) FROM reporting.fact_attendance_monthly').fetchone()[0]
        if attendance_cutoff!=cutoff:raise ValueError('Source observation cutoffs disagree')
        records=rows(con,'SELECT * FROM reporting.fact_attendance_monthly ORDER BY attendance_fact_id')
        # Independently reconcile every annual modelling roster to supplied headcount.
        roster=[]
        for year in [2020,2021,2022,2023,2024,2025,2026]:
            day=date(year,9,30);snapshot=snapshots(employees,[day],cutoff)
            expected=con.execute('SELECT sum(headcount_end) FROM reporting.fact_headcount_monthly WHERE month_start_date=?',[day.replace(day=1)]).fetchone()[0]
            if len(snapshot)!=expected:raise ValueError('Historical employee roster does not reconcile')
            roster.append(dict(as_of_date=day,employees=len(snapshot),source_headcount=expected))
        model,report,predictions=attrition_research(employees,cutoff)
        measurements=attendance_measurements(records);boundary=date(2026,3,31)
        reference=fit_statistical_reference(measurements,boundary);screen=statistical_screen(measurements,boundary,reference)
        original_ai={str(r[0]).replace('AF-','FA-',1) for r in con.execute("SELECT record_id FROM reporting_history.fact_anomaly WHERE source_dataset='attendance_monthly_features' AND flagged='Y'").fetchall()}
        current=con.execute("SELECT (SELECT count(*) FROM reporting.fact_attrition_risk),(SELECT count(*) FROM reporting.fact_anomaly)").fetchone()
        dq=json.loads(con.execute("SELECT report_json FROM remediation.quality_results WHERE check_id='DQ-C11'").fetchone()[0])
        original_counts=con.execute('SELECT count(*) FROM raw.fact_attrition_risk').fetchone()[0]
        recovered=con.execute('SELECT count(*) FROM reporting_history.fact_attrition_risk').fetchone()[0]
        retained=con.execute("SELECT count(*) FROM remediation.risk_cohort_review WHERE decision LIKE 'QUARANTINED%'").fetchone()[0]
        source_anomalies=con.execute('SELECT count(*) FROM reporting_history.fact_anomaly').fetchone()[0]
        anomaly_times=con.execute('SELECT min(scored_at),max(scored_at) FROM reporting_history.fact_anomaly').fetchone()
        # Execute the actual unchanged C11 SQL on the current reporting inputs.
        con.execute('CREATE TEMP VIEW i_fact_attrition_risk AS SELECT * FROM reporting.fact_attrition_risk')
        con.execute('CREATE TEMP VIEW i_fact_anomaly AS SELECT * FROM reporting.fact_anomaly')
        con.execute('CREATE TEMP TABLE i_context(batch_date DATE,load_at TIMESTAMPTZ)')
        con.execute('INSERT INTO i_context VALUES (?,?)',[scored_at.date(),scored_at])
        c11_rows=con.execute((ROOT/'sql/dq/DQ-C11.sql').read_text()).fetchall()
    if sha(database)!=receipt['database']:raise ValueError('Reporting artifact changed during research')
    if sha(Path(__file__))!=code_before:raise ValueError('Research code changed during execution')
    flagged={r['record_id'] for r in screen if r['statistical_flag']}
    report.update(source_cutoff=cutoff,executed_at=scored_at,source_database_sha256=receipt['database'],
        source_generation=generation.name,annual_roster_reconciliation=roster,
        canonical_model_sha256=hashlib.sha256(json.dumps(model,sort_keys=True).encode()).hexdigest(),
        research_code_sha256=code_before,
        runtime_versions=dict(python=platform.python_version(),numpy=np.__version__,scipy=version('scipy'),duckdb=version('duckdb')),
        historical_risk_records=recovered,retained_off_cohort_records=retained,original_risk_records=original_counts,
        original_historical_anomaly_records=source_anomalies,current_risk_records=current[0],current_anomaly_records=current[1],
        source_anomaly_scoring_range=anomaly_times,earliest_current_risk_as_of=scored_at.date()-timedelta(days=7),
        newly_integrated_current_records=0,official_c11_status=dq['status'],c11_sql_returned_rows=len(c11_rows),
        c11_empty_dependency_guard_preserved=True,
        current_obstacle='Verified population and feature cutoff is older than seven days. '
            'Execution time is not an observation/prediction as-of date. No October roster/outcomes are supplied.',
        integration_decision='Restricted research artifacts only; no official feed, source, reporting generation, approval or disclosure state changed.',
        generated_holdout_predictions=len(predictions),
        statistical_detection=dict(method='Department-specific training-only upper Q3 + 3*IQR screening',
            source_records=len(records),accepted_measurement_records=len(measurements),
            excluded_unresolved_reference_records=len(records)-len(measurements),
            reference_period_records=sum(r['period']<=boundary for r in measurements),
            reference_through=boundary,monitoring_from=date(2026,4,1),source_cutoff=cutoff,scored_at=scored_at,
            reference_groups=len(reference),monitor_records=len({r['record_id'] for r in screen}),
            evaluated_measurements=sum(r['status']=='EVALUATED' for r in screen),
            abstained_measurements=sum(r['status']!='EVALUATED' for r in screen),flagged_records=len(flagged),
            flagged_measurements=sum(r['statistical_flag'] is True for r in screen),
            overlap_with_source_ai_flagged_records=len(flagged & original_ai),
            probability_or_existing_ai_feed=False,
            limitations='No verified anomaly ground truth; source AI agreement is descriptive, not precision/recall. '
                'Zero-IQR and small reference groups abstain. No money exposure is estimated.'))
    write_json(destination/'model.json',model);write_json(destination/'report.json',report)
    write_json(destination/'statistical_reference.json',[dict(department=k[0],measure=k[1],**v) for k,v in sorted(reference.items())])
    pd.DataFrame(predictions).to_csv(destination/'holdout_predictions.csv',index=False)
    pd.DataFrame(screen).to_csv(destination/'statistical_screen.csv',index=False)
    write_json(destination/'artifact_hashes.json',{p.name:sha(p) for p in sorted(destination.iterdir()) if p.is_file()})
    print(json.dumps(dict(directory=str(destination),test=report['test'],bootstrap=report['bootstrap'],
        predictive_improvement=report['evidence_of_predictive_improvement'],dq_c11=report['official_c11_status'],
        statistical_detection=report['statistical_detection']),default=str))
    return destination,report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent',type=Path,default=ROOT/'data/remediation')
    parser.add_argument('--output',type=Path,default=ROOT/'data/logs/pq06_completion/research')
    args=parser.parse_args();run(args.parent,args.output)
