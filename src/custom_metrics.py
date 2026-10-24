"""Custom mini-challenge metrics; official catalog and definitions are untouched.

SQL results are privileged candidates. Only ratios of already-authorized M02/M03
counts may cross the company reporting boundary; no additional query is released.
"""
from .etl import ROOT

SQL=ROOT/'sql/custom/hiring_to_exit_ratio.sql'
VIEW='reporting_custom.hiring_to_exit_ratio'


def deploy(con):
    con.execute('CREATE SCHEMA reporting_custom')
    con.execute(f'CREATE VIEW {VIEW} AS '+SQL.read_text(encoding='utf-8'))


def select_ratio(con,start,end,departments):
    """Trusted SQL aggregation of additive inputs for one consistent scope."""
    result=con.execute(f'''WITH selected AS (
        SELECT * FROM {VIEW}
        WHERE month_start_date BETWEEN ? AND ? AND department_id IN (SELECT unnest(?))
    ), totals AS (
        SELECT sum(total_hires) AS total_hires,sum(total_exits) AS total_exits,
               count(*) AS cells,count(*) FILTER(WHERE calculation_status='MISSING_INPUT') AS missing
        FROM selected
    ) SELECT total_hires,total_exits,
        CASE WHEN cells=0 OR missing>0 THEN 'MISSING_INPUT'
             WHEN total_exits=0 THEN 'ZERO_EXITS' ELSE 'AVAILABLE' END AS calculation_status,
        CASE WHEN cells>0 AND missing=0 AND total_exits>0
             THEN total_hires::DOUBLE/nullif(total_exits,0) END AS value
    FROM totals''',[start,end,list(departments)]).fetchone()
    return dict(zip(('total_hires','total_exits','calculation_status','value'),result))


def authorized_ratio(result,hires,exits):
    """Do not expose SQL inputs or a ratio when either contributor count is hidden."""
    if hires is None or exits is None:
        return dict(value=None,calculation_status='PRIVACY_SUPPRESSED')
    if result['calculation_status']=='MISSING_INPUT':
        return dict(value=None,calculation_status='MISSING_INPUT')
    if result['total_hires']!=hires or result['total_exits']!=exits:
        from .metric_governance import deny
        deny('CUSTOM_METRIC_RECONCILIATION_FAILED')
    return dict(value=result['value'],calculation_status=result['calculation_status'])
