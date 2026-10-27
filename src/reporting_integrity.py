"""Host integrity receipts. A local review receipt is not business certification."""

import hashlib
import hmac
import json
from pathlib import Path
import secrets

from .etl import ROOT


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def code_hashes():
    modules=('reporting_remediation','reporting_quality','reporting_integrity','company_reporting','verify_reporting','custom_metrics',
             'dictionary_validation','workforce_privacy','etl','incremental_etl','warehouse','warehouse_schema','validation','database','contracts',
             'metrics','metric_catalog','metric_inputs','metric_finance','metric_productivity',
             'dq','dq_catalog','dq_privacy','dq_storage','verify_metrics','verify_metric_productivity','verify_warehouse',
             'reporting_corrections','attendance_calendar','attendance_metrics','attendance_reporting','attendance_privacy')
    paths=[ROOT/'src'/f'{name}.py' for name in modules]+list((ROOT/'sql').rglob('*.sql'))
    paths += [ROOT/'03_Data/PulseIQ_Dataset.xlsx',*[ROOT/'03_Data/csv'/f'{name}.csv'
        for name in ('metric_dictionary','data_dictionary','data_contracts','dq_checks_catalog')]]
    return {p.relative_to(ROOT).as_posix():sha(p) for p in sorted(paths)}


def signature(key,payload):
    return hmac.new(key,json.dumps(payload,sort_keys=True).encode(),hashlib.sha256).hexdigest()


def ledger_state(con):
    history=con.execute('SELECT * FROM disclosures ORDER BY query_key').fetchall()
    extra=con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name='pq06_quantitative_atoms' AND table_schema='main'").fetchone()[0]
    state={'disclosures':history,'pq06_quantitative_atoms':con.execute('SELECT * FROM pq06_quantitative_atoms ORDER BY atom_key').fetchall()} if extra else history
    reproof=con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name='pq06_quantitative_reproofs' AND table_schema='main'").fetchone()[0]
    if reproof:
        state['pq06_quantitative_reproofs']=con.execute('SELECT * FROM pq06_quantitative_reproofs ORDER BY atom_key,proof_code').fetchall()
    partitions=con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name='pq06_leave_partitions' AND table_schema='main'").fetchone()[0]
    if partitions:
        state['pq06_leave_partitions']=con.execute('SELECT * FROM pq06_leave_partitions ORDER BY atom_key,proof_code').fetchall()
    return hashlib.sha256(json.dumps(state,default=str,separators=(',',':')).encode()).hexdigest()


def check_ledger(parent,con):
    from .metric_governance import deny
    path=parent/'privacy_receipt.json'
    if not path.exists():
        if con.execute('SELECT count(*) FROM disclosures').fetchone()[0]:
            deny('DISCLOSURE_HISTORY_INTEGRITY')
        return
    try:
        record=json.loads(path.read_text())
        if record['state']!=ledger_state(con) or not hmac.compare_digest(record['signature'],signature((parent/'host_key.bin').read_bytes(),{'state':record['state']})):
            deny('DISCLOSURE_HISTORY_INTEGRITY')
    except (OSError,ValueError,KeyError):
        deny('DISCLOSURE_HISTORY_INTEGRITY')


def anchor_ledger(parent,con):
    state=ledger_state(con)
    record=dict(state=state,signature=signature((parent/'host_key.bin').read_bytes(),{'state':state}))
    temporary=parent/'privacy_receipt.pending'
    temporary.write_text(json.dumps(record),encoding='utf-8')
    temporary.replace(parent/'privacy_receipt.json')


def seal(parent,generation):
    key_file=parent/'host_key.bin'
    if not key_file.exists():
        key_file.write_bytes(secrets.token_bytes(32))
    payload=dict(database=sha(generation/'company.duckdb'),report=sha(generation/'report.json'),code=code_hashes())
    (generation/'manifest.json').write_text(json.dumps(dict(payload=payload,
        signature=signature(key_file.read_bytes(),payload)),indent=2),encoding='utf-8')


def verify(parent,generation):
    from .metric_governance import deny, Denied
    try:
        key=(parent/'host_key.bin').read_bytes()
        manifest=json.loads((generation/'manifest.json').read_text())
        payload=manifest['payload']
        if (len(key)<32 or not hmac.compare_digest(manifest['signature'],signature(key,payload))
            or payload['code']!=code_hashes() or payload['database']!=sha(generation/'company.duckdb')
            or payload['report']!=sha(generation/'report.json')
            or (generation/'company.duckdb.wal').exists()):
            deny('REPORTING_ARTIFACT_CHANGED')
        return payload
    except Denied:
        raise
    except (OSError,ValueError,KeyError):
        deny('REPORTING_ARTIFACT_UNAVAILABLE')
