"""Coordinate existing PQ-01/PQ-02 interfaces and persist PQ-03 before gating."""

import argparse
from datetime import date
from pathlib import Path
from uuid import uuid4

from .dq import run_quality
from .etl import ROOT, run_pipeline
from .warehouse import build_warehouse


def run_all(database=None, evidence_dir=None, *, batch_date, policy='critical',
            source_dir=None, workbook=None, evaluation_at=None, incremental=False):
    database = Path(database or ROOT/'data/pulseiq.duckdb')
    evidence_dir = Path(evidence_dir or database.parent/'logs/pq03')
    attempt = evidence_dir/f'load_{uuid4().hex}'
    etl,warehouse,error = None,None,None
    stage = 'ETL'
    try:
        etl = run_pipeline(source_dir=source_dir,workbook=workbook,database=database,log_dir=attempt/'etl',incremental=incremental)
        if etl['status']=='FAILED':
            error = 'ETL_FAILED'
        else:
            stage = 'WAREHOUSE'
            warehouse = build_warehouse(database,attempt/'warehouse')
            if not warehouse['published']:
                error = 'WAREHOUSE_FAILED'
    except Exception as exc:
        error = f'{stage}_{type(exc).__name__}'
    quality = run_quality(database,evidence_dir,batch_date=batch_date,evaluation_at=evaluation_at,
                          policy=policy,source_dir=source_dir,workbook=workbook,upstream_error=error)
    return dict(etl=etl,warehouse=warehouse,quality=quality,upstream_error=error,
                gate_decision=quality['gate_decision'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,default=ROOT/'data/pulseiq.duckdb')
    parser.add_argument('--evidence-dir',type=Path)
    parser.add_argument('--batch-date',type=date.fromisoformat,required=True)
    parser.add_argument('--policy',choices=['critical','all'],default='critical')
    parser.add_argument('--incremental',action='store_true')
    result = run_all(**vars(parser.parse_args()))
    print(f"Coordinated load gate={result['gate_decision']}")
    return int(result['gate_decision']=='BLOCK')


if __name__=='__main__':
    raise SystemExit(main())
