"""Partition validation cache with atomic current-snapshot publication.

Sources still undergo complete manifest/hash scans. Only changed or dependency-
invalidated partitions execute contract/dictionary validation. Monthly deltas
replace affected partitions atomically; unchanged business records remain stored.
Current-run provenance advances across the snapshot for PQ-02/PQ-03 lineage.
"""
import hashlib
import json
import re

from .database import quote
from .validation import Source, Validation, validate, parse_value, is_blank


# Only documented date/month roles. Mixed-date attrition batches, SCD histories,
# task boards and reference feeds stay whole; no invented monthly assignments.
MONTH_COLUMNS={
    'fact_payroll':'period_end_date','fact_attendance_monthly':'period_end_date',
    'fact_headcount_monthly':'month_start_date','fact_ledger':'posting_period',
    'fact_invoice':'invoice_date','fact_invoice_payment':'payment_date',
    'fact_expense':'expense_date','fact_anomaly':'period','fact_forecast':'forecast_month',
    'budget_payroll_dept_month':'month_start_date',
}


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,default=str,separators=(',',':')).encode()).hexdigest()


def table_digest(con,table):
    result={}
    for schema in ('raw','clean','quarantine'):
        present=con.execute('SELECT count(*) FROM information_schema.tables WHERE table_schema=? AND table_name=?',[schema,table]).fetchone()[0]
        if present:
            name=f'{schema}.{quote(table)}'
            result[schema]=[con.execute(f'DESCRIBE {name}').fetchall(),con.execute(f'SELECT * FROM {name} ORDER BY ALL').fetchall()]
    result['decision_cache']=con.execute('''SELECT partition_key,input_hash,dependency_hash,validation_json
        FROM audit.incremental_partitions WHERE table_name=? ORDER BY partition_key''',[table]).fetchall()
    return digest(result)


def subset(source,indices):
    return Source(source.frame.iloc[indices].reset_index(drop=True),[source.values[i] for i in indices],
                  [source.line_ends[i] for i in indices],
                  {j:source.row_errors[i] for j,i in enumerate(indices) if i in source.row_errors})


class PartitionCache:
    def __init__(self,con,sources,contracts,workbook_hash,dictionary_types):
        from .etl import ROOT
        self.con=con; self.sources=sources; self.contracts=contracts; self.dictionary_types=dictionary_types
        self.engine=digest([workbook_hash,dictionary_types,
            {name:hashlib.sha256((ROOT/'src'/f'{name}.py').read_bytes()).hexdigest()
             for name in ('etl','incremental_etl','validation','contracts','database','dictionary_validation')}])
        self.source_hash={name:digest([list(s.frame.columns),s.values,s.row_errors]) for name,s in sources.items()}
        con.execute('''CREATE TABLE IF NOT EXISTS audit.incremental_partitions(
            table_name VARCHAR,partition_key VARCHAR,input_hash VARCHAR,dependency_hash VARCHAR,
            validation_json VARCHAR,PRIMARY KEY(table_name,partition_key))''')
        con.execute('''CREATE TABLE IF NOT EXISTS audit.incremental_snapshots(
            table_name VARCHAR PRIMARY KEY,snapshot_hash VARCHAR)''')
        self.plans={}

    def prepare(self,table,source,context):
        rules=self.contracts.get(table,[])
        dependencies={k:v for k,v in self.source_hash.items() if not k.startswith('fact_')}
        if table=='fact_anomaly':
            dependencies.update({k:self.source_hash.get(k) for k in ('fact_payroll','fact_attendance_monthly')})
        dependency=digest([self.engine,dependencies,list(source.frame.columns)])
        duplicates={c.name:source.frame[c.name].duplicated(keep=False).tolist()
                    for c in rules if c.rule.startswith('unique') and c.name in source.frame}
        partitions={}
        field=MONTH_COLUMNS.get(table)
        for i in range(len(source.frame)):
            key='WHOLE_FEED'
            if field and field in source.frame:
                value=source.frame.iloc[i][field]
                try:
                    day=parse_value(str(value)+'-01' if field=='posting_period' else value,'date')
                    key=day.strftime('%Y-%m') if day else 'INVALID_DATE'
                except (ValueError,TypeError): key='INVALID_DATE'
            partitions.setdefault(key,[]).append(i)
        if not partitions: partitions={'EMPTY_FEED':[]}
        old={r[0]:r[1:] for r in self.con.execute('''SELECT partition_key,input_hash,dependency_hash,validation_json
            FROM audit.incremental_partitions WHERE table_name=?''',[table]).fetchall()}
        saved=self.con.execute('SELECT snapshot_hash FROM audit.incremental_snapshots WHERE table_name=?',[table]).fetchone()
        intact=bool(saved and saved[0]==table_digest(self.con,table))
        hashes={key:digest([(i,source.values[i],source.line_ends[i],source.row_errors.get(i),
                           {name:flags[i] for name,flags in duplicates.items()}) for i in indices])
                for key,indices in partitions.items()}
        reused={key for key in partitions if intact and key in old and old[key][:2]==(hashes[key],dependency)
                and not json.loads(old[key][2])['schema_errors']}
        changed=sorted(i for key,indices in partitions.items() if key not in reused for i in indices)
        delta=subset(source,changed)
        validation=validate(delta,rules,context) if rules else Validation(
            [list(delta.row_errors.get(i,[])) for i in range(len(delta.frame))],{},
            ['NO_CONTRACT: loaded as raw only; passed count is ingestion acceptance, not business validation.'],[])
        # Cross-partition duplicate identities invalidate ALL affected partitions.
        for name,flags in duplicates.items():
            for j,i in enumerate(changed):
                if flags[i] and not is_blank(source.frame.iloc[i][name]):
                    reason=f'RULE: {name}: duplicate identifier (all occurrences quarantined)'
                    if reason not in validation.reasons[j]: validation.reasons[j].append(reason)
        coverage=None
        if self.dictionary_types:
            from .dictionary_validation import supplement
            coverage=supplement(table,delta,validation,rules,context['data_dictionary'].to_dict('records'))
        reasons=[[] for _ in range(len(source.frame))]
        typed={c:[None]*len(source.frame) for c in validation.typed}
        warnings=list(validation.warnings); errors=list(validation.schema_errors)
        kinds={c.name:c.data_type for c in rules}
        for key in reused:
            cached=json.loads(old[key][2])
            warnings.extend(cached['warnings']); errors.extend(cached['schema_errors'])
            for j,i in enumerate(partitions[key]):
                reasons[i]=cached['reasons'][j]
                for name,values in cached['typed'].items():
                    typed.setdefault(name,[None]*len(source.frame))[i]=parse_value(values[j],kinds[name])
        for j,i in enumerate(changed):
            reasons[i]=validation.reasons[j]
            for name,values in validation.typed.items(): typed[name][i]=values[j]
        combined=Validation(reasons,typed,list(dict.fromkeys(warnings)),list(dict.fromkeys(errors)))
        info=dict(mode='PARTITION_INCREMENTAL',month_column=field if field in source.frame else None,
                  changed_partitions=sorted(set(partitions)-reused),reused_partitions=sorted(reused),
                  removed_partitions=sorted(set(old)-set(partitions)),rows_revalidated=len(changed),
                  rows_reused=len(source.frame)-len(changed),snapshot_intact=intact,
                  publication='Atomic current snapshots; unchanged validation decisions reused')
        self.plans[table]=(partitions,hashes,dependency,combined)
        return combined,coverage,info

    def publish_delta(self,table,source,validation,rules,run_id,started,info):
        """Merge only affected months; do not republish retained business rows."""
        from .database import reconcile,sql_type
        from .validation import original_values
        partitions,_,_,_=self.plans[table]
        kept=sorted(i+1 for key in info['reused_partitions'] for i in partitions[key])
        changed=sorted(i for key in info['changed_partitions'] for i in partitions[key])
        delta=subset(source,changed)
        decision=Validation([validation.reasons[i] for i in changed],
            {name:[values[i] for i in changed] for name,values in validation.typed.items()},
            validation.warnings,validation.schema_errors)
        raw=delta.frame.copy()
        raw['_pq_source_table']=table
        raw['_pq_record_number']=[i+1 for i in changed]
        raw['_pq_line_end']=delta.line_ends
        raw['_pq_original_json']=[original_values(delta,i) for i in range(len(delta.frame))]
        raw['_pq_run_id']=run_id; raw['_pq_processed_at']=started.isoformat()
        rejected=raw.iloc[decision.rejected].copy()
        rejected['_pq_failure_level']='ROW'
        rejected['_pq_errors_json']=[json.dumps(decision.reasons[i],ensure_ascii=False) for i in decision.rejected]
        def insert_frame(schema,frame):
            name=f'{schema}.{quote(table)}'
            types=self.con.execute(f'DESCRIBE {name}').fetchall()
            self.con.register('_pq_incremental_delta',frame)
            try:
                fields=','.join(f'CAST({quote(column)} AS {kind})' for column,kind,*_ in types)
                self.con.execute(f'INSERT INTO {name} SELECT {fields} FROM _pq_incremental_delta')
            finally: self.con.unregister('_pq_incremental_delta')
        for schema in ('raw','quarantine'):
            name=f'{schema}.{quote(table)}'
            self.con.execute(f'DELETE FROM {name} WHERE _pq_record_number NOT IN (SELECT unnest(?))',[kept])
            self.con.execute(f'UPDATE {name} SET _pq_run_id=?,_pq_processed_at=?',[run_id,started])
            insert_frame(schema,raw if schema=='raw' else rejected)
        if rules:
            name=f'clean.{quote(table)}'
            old_types={r[0]:r[1] for r in self.con.execute(f'DESCRIBE {name}').fetchall()}
            new_types={c.name:sql_type(c,[decision.typed[c.name][i] for i in decision.accepted]) for c in rules}
            for column,kind in old_types.items():
                if kind!=new_types[column]:
                    a=re.fullmatch(r'DECIMAL\((\d+),(\d+)\)',kind)
                    b=re.fullmatch(r'DECIMAL\((\d+),(\d+)\)',new_types[column])
                    if not a or not b: raise ValueError('Incremental clean schema changed; use a full rebuild')
                    scale=max(int(a[2]),int(b[2]))
                    # DuckDB raises on integral overflow; never narrow/round scale.
                    self.con.execute(f'ALTER TABLE {name} ALTER COLUMN {quote(column)} TYPE DECIMAL(38,{scale})')
            field=quote(info['month_column'])
            self.con.execute(f'''DELETE FROM {name} WHERE coalesce(substr({field}::VARCHAR,1,7),'INVALID_DATE')
                NOT IN(SELECT unnest(?))''',[info['reused_partitions']])
            accepted=delta.frame.iloc[decision.accepted][[c.name for c in rules]].copy()
            for column in accepted:
                accepted[column]=accepted[column].map(lambda v:None if is_blank(v) else v)
            insert_frame('clean',accepted)
        incoming=self.con.execute(f'SELECT count(*) FROM raw.{quote(table)}').fetchone()[0]
        rejected=self.con.execute(f'SELECT count(*) FROM quarantine.{quote(table)}').fetchone()[0]
        accepted=self.con.execute(f'SELECT count(*) FROM clean.{quote(table)}').fetchone()[0] if rules else len(validation.accepted)
        info['publication']='PARTITION_MERGE: affected months replaced; retained business records reused'
        return incoming,accepted,rejected,reconcile(incoming,accepted,rejected)

    def store(self,table):
        partitions,hashes,dependency,validation=self.plans[table]
        self.con.execute('DELETE FROM audit.incremental_partitions WHERE table_name=?',[table])
        for key,indices in partitions.items():
            payload=dict(reasons=[validation.reasons[i] for i in indices],
                typed={name:[None if values[i] is None else str(values[i]) for i in indices]
                       for name,values in validation.typed.items()},
                warnings=validation.warnings,schema_errors=validation.schema_errors)
            self.con.execute('INSERT INTO audit.incremental_partitions VALUES (?,?,?,?,?)',
                [table,key,hashes[key],dependency,json.dumps(payload)])
        self.con.execute('INSERT OR REPLACE INTO audit.incremental_snapshots VALUES (?,?)',[table,table_digest(self.con,table)])
