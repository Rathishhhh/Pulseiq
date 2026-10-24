"""Full/incremental/correction equivalence and fail-safe validation decisions."""
import csv
import json

import duckdb
import pytest

from src.etl import run_pipeline


def forecast(project,rows):
    # This fixture declares its monthly date role in both authoritative exports.
    # It does not borrow/invent a partition for an uncontracted clean column.
    from openpyxl import load_workbook
    contracts=project['source_dir']/'data_contracts.csv'
    with contracts.open(encoding='utf-8',newline='') as f: definitions=list(csv.reader(f))
    if not any(r[1]=='forecast_month' for r in definitions[1:]):
        rule=['Fixture (fact_forecast)','forecast_month','date','no','first day of month','Fixture partition date']
        with contracts.open('a',encoding='utf-8',newline='') as f: csv.writer(f).writerow(rule)
        book=load_workbook(project['workbook']); book['data_contracts'].append(rule)
        book.save(project['workbook']); book.close()
    with (project['source_dir']/'fact_forecast.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.writer(f); writer.writerow(['id','forecast_month']); writer.writerows(rows)


def run(project):
    result=run_pipeline(**project,incremental=True)
    assert result['status']!='FAILED',result.get('error')
    assert len(result['tables'])==29
    assert all(r['rows_in']==r['rows_passed']+r['rows_quarantined'] and r['discrepancy']==0 for r in result['tables'])
    return next(r for r in result['tables'] if r['table']=='fact_forecast')


def test_append_new_month_reuses_old_validation_and_keeps_accepted_rows(fixture_project,monkeypatch):
    from src import incremental_etl
    forecast(fixture_project,[(1,'2026-01-01'),(2,'2026-02-01')])
    assert run(fixture_project)['incremental']['rows_revalidated']==2
    calls=[]; original=incremental_etl.validate
    def tracked(source,rules,context):
        if 'forecast_month' in source.frame: calls.append(len(source.frame))
        return original(source,rules,context)
    monkeypatch.setattr(incremental_etl,'validate',tracked)
    assert run(fixture_project)['incremental']['rows_reused']==2
    with duckdb.connect(str(fixture_project['database'])) as c:
        clean_oid=c.execute("SELECT table_oid FROM duckdb_tables() WHERE schema_name='clean' AND table_name='fact_forecast'").fetchone()[0]
    forecast(fixture_project,[(1,'2026-01-01'),(2,'2026-02-01'),(3,'2026-03-01')])
    result=run(fixture_project)
    assert result['incremental']['changed_partitions']==['2026-03']
    assert result['incremental']['reused_partitions']==['2026-01','2026-02']
    assert calls==[0,1]  # Unchanged records never execute their validation rules.
    with duckdb.connect(str(fixture_project['database'])) as c:
        assert c.execute("SELECT table_oid FROM duckdb_tables() WHERE schema_name='clean' AND table_name='fact_forecast'").fetchone()[0]==clean_oid
        assert c.execute('SELECT id FROM clean.fact_forecast ORDER BY id').fetchall()==[(1,),(2,),(3,)]
        assert c.execute('SELECT count(DISTINCT _pq_run_id) FROM raw.fact_forecast').fetchone()[0]==1
    assert run(fixture_project)['incremental']['rows_revalidated']==0


def test_corrected_partition_quarantine_removal_and_idempotence(fixture_project):
    forecast(fixture_project,[(1,'2026-01-01'),(-2,'2026-02-01'),(3,'2026-03-01')])
    assert run(fixture_project)['rows_quarantined']==1
    forecast(fixture_project,[(1,'2026-01-01'),(2,'2026-02-01'),(3,'2026-03-01')])
    changed=run(fixture_project)
    assert changed['incremental']['rows_revalidated']==1 and changed['rows_quarantined']==0
    assert run(fixture_project)['incremental']['rows_revalidated']==0
    forecast(fixture_project,[(1,'2026-01-01'),(2,'2026-02-01')])
    assert run(fixture_project)['incremental']['removed_partitions']==['2026-03']
    with duckdb.connect(str(fixture_project['database'])) as c:
        assert c.execute('SELECT count(*) FROM clean.fact_forecast').fetchone()[0]==2
    assert run_pipeline(**fixture_project)['status']!='FAILED'
    with duckdb.connect(str(fixture_project['database'])) as c:
        assert c.execute('SELECT id FROM clean.fact_forecast ORDER BY id').fetchall()==[(1,),(2,)]


@pytest.mark.parametrize('target',['business','cache'])
def test_tampered_snapshot_or_cached_decision_forces_revalidation(fixture_project,target):
    forecast(fixture_project,[(1,'2026-01-01'),(-2,'2026-02-01')]); run(fixture_project)
    with duckdb.connect(str(fixture_project['database'])) as c:
        if target=='business': c.execute('UPDATE clean.fact_forecast SET id=100')
        else: c.execute("UPDATE audit.incremental_partitions SET validation_json='{}' WHERE table_name='fact_forecast'")
    result=run(fixture_project)
    assert result['incremental']['rows_revalidated']==2
    assert result['rows_quarantined']==1


def test_changed_reference_invalidates_dependent_feed(fixture_project):
    forecast(fixture_project,[(1,'2026-01-01')]); run(fixture_project)
    (fixture_project['source_dir']/'dim_employee.csv').write_text('id\n1\n2\n',encoding='utf-8')
    assert run(fixture_project)['incremental']['rows_revalidated']==1


def test_missing_source_fails_without_publishing_partial_increment(fixture_project):
    run(fixture_project)
    (fixture_project['source_dir']/'fact_task.csv').unlink()
    result=run_pipeline(**fixture_project,incremental=True)
    assert result['status']=='FAILED'
    with duckdb.connect(str(fixture_project['database'])) as c:
        assert c.execute('SELECT count(*) FROM raw.fact_task').fetchone()[0]==3


def test_duplicate_ids_cross_months_invalidate_both_partitions(tmp_path):
    from src.incremental_etl import PartitionCache
    from src.contracts import ColumnContract
    from src.validation import read_csv
    from src.database import initialize,publish_source
    from datetime import datetime,timezone
    path=tmp_path/'rows.csv'
    rules=[ColumnContract('forecast_id','string',False,'unique FC-nnnn'),ColumnContract('forecast_month','date',False,'first day of month')]
    with duckdb.connect() as c:
        initialize(c)
        def load(text):
            path.write_text('forecast_id,forecast_month\n'+text,encoding='utf-8'); source=read_csv(path)
            cache=PartitionCache(c,{'fact_forecast':source},{'fact_forecast':rules},'fixture',False)
            validation,_,info=cache.prepare('fact_forecast',source,{'fact_forecast':source.frame})
            publish_source(c,'fact_forecast',source,validation,rules,'fixture',datetime.now(timezone.utc))
            cache.store('fact_forecast'); return validation,info
        load('FC-0001,2026-01-01\nFC-0002,2026-02-01\n')
        validation,info=load('FC-0001,2026-01-01\nFC-0001,2026-02-01\n')
        assert info['rows_revalidated']==2 and len(validation.rejected)==2
        assert c.execute('SELECT count(*) FROM clean.fact_forecast').fetchone()[0]==0
