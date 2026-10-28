"""PQ-08 native team/sprint components; governed definitions remain unchanged."""
from collections import Counter, defaultdict
from datetime import date
from .metric_governance import deny

CUTOFF = date(2026, 9, 30)
MEASURES = ('velocity', 'cycle', 'on_time', 'blocked', 'reopened', 'overdue',
            'done', 'eligible', 'cancelled', 'assigned', 'on_time_done', 'cycle_days')


def rows(con, sql):
    result = con.execute(sql)
    return [dict(zip([c[0] for c in result.description], r)) for r in result.fetchall()]


def components(tasks):
    done = [r for r in tasks if r['status'] == 'Done']
    eligible = [r for r in tasks if r['status'] != 'Cancelled']
    days = sum((r['completed_date']-r['started_date']).days for r in done)
    timely = sum(r['completed_date'] <= r['due_date'] for r in done)
    return dict(velocity=sum(r['story_points'] for r in done), cycle=days/len(done) if done else None,
        on_time=100*timely/len(done) if done else None, cycle_days=days, on_time_done=timely,
        done=len(done), eligible=len(eligible), assigned=len(tasks), cancelled=len(tasks)-len(eligible),
        blocked=sum(r['status']=='Blocked' for r in eligible),
        reopened=sum(r['reopened_count']>0 for r in eligible),
        overdue=sum(r['status'] not in ('Done','Cancelled') and r['due_date']<CUTOFF for r in tasks),
        work_mix=dict(Counter(r['task_type'] for r in tasks)))


def permissions(tasks, minimum=5):
    """Official task-population minima, applied at the indivisible native grain.

    Cancelled-only qualified populations have zero completed points, not missing
    work. Rates with no Done tasks remain undefined. Positive workflow categories
    need not each contain five tasks: their reporting population must qualify.
    """
    c=components(tasks)
    allowed=set(MEASURES) if len(tasks)>=minimum else set()
    if c['eligible'] and c['eligible']<minimum:
        # Assigned minus Cancelled would recover the small M22 population;
        # Done and that remainder could then reconstruct its restricted rate.
        # Keep the whole native cell private, including workload components.
        allowed.clear()
    if 0<c['done']<minimum:
        allowed-= {'cycle','on_time','cycle_days','on_time_done'}
    return allowed


def load(con):
    teams=rows(con,'SELECT team_id,team_name,active_members,planning_cadence FROM reporting.dim_team ORDER BY team_id')
    sprints=rows(con,'SELECT sprint_id,sprint_name,start_date,end_date,working_days FROM reporting.dim_sprint ORDER BY start_date,sprint_id')
    tasks=rows(con,'''SELECT task_id,team_id,sprint_id,task_type,story_points,created_date,started_date,
        due_date,completed_date,status,reopened_count,completed_on_time,is_overdue_at_cutoff
        FROM reporting.fact_task ORDER BY task_id''')
    tids={r['team_id'] for r in teams}; sd={r['sprint_id']:r for r in sprints}
    if len({r['task_id'] for r in tasks})!=len(tasks):deny('PQ08_INVALID_SOURCE')
    native=defaultdict(list)
    for r in tasks:
        if (r['team_id'] not in tids or r['sprint_id'] not in sd or
            r['status'] not in ('Done','In Progress','Blocked','To Do','Cancelled') or
            r['task_type'] not in ('Feature','Bug','Chore','Spike') or
            r['story_points'] not in (1,2,3,5,8,13) or
            type(r['reopened_count']) is not int or r['reopened_count']<0 or
            r['due_date']!=sd[r['sprint_id']]['end_date'] or
            r['created_date'] is None or
            (r['started_date'] is None and r['status']!='To Do') or
            (r['started_date'] is not None and r['started_date']<r['created_date'])):
            deny('PQ08_INVALID_SOURCE')
        if r['status']=='Done' and (not r['completed_date'] or not r['started_date'] or
            r['completed_date']<r['started_date'] or
            r['completed_on_time']!=('Y' if r['completed_date']<=r['due_date'] else 'N')):
            deny('PQ08_INVALID_SOURCE')
        overdue=r['status'] not in ('Done','Cancelled') and r['due_date']<CUTOFF
        if r['is_overdue_at_cutoff']!=('Y' if overdue else 'N'):deny('PQ08_INVALID_SOURCE')
        native[r['team_id'],r['sprint_id']].append(r)
    # Views are deployed in the sealed reporting schema, never recreated here.
    for mid,field,num,den in [('M23','on_time','on_time_done','done'),
                              ('M24','velocity','velocity','done'),('M25','cycle','cycle_days','done')]:
        governed=rows(con,f'SELECT * FROM reporting_metrics.{mid}')
        if {(r['team_id'],r['sprint_id']) for r in governed}!=set(native):deny('PQ08_RECONCILIATION_FAILED')
        for r in governed:
            c=components(native[r['team_id'],r['sprint_id']])
            if (r['calculation_status'] not in ('AVAILABLE_PROVISIONAL','ZERO_DENOMINATOR') or
                float(r['numerator'] or 0)!=c[num] or r['denominator']!=c[den] or
                (r['value'] is None)!=(c[field] is None) or
                (r['value'] is not None and abs(float(r['value'])-c[field])>1e-9)):
                deny('PQ08_RECONCILIATION_FAILED')
    return teams,sprints,native


def aggregate(parts, masks):
    """Only unions of whole native cells: an unsafe cell cannot hide in a total."""
    all_tasks=[r for p in parts for r in p]
    result=components(all_tasks)
    statuses={}
    for field in MEASURES:
        if not parts or any(not p for p in parts):
            result[field]=None;statuses[field]='NO_SOURCE_DATA'
        elif not all(field in mask for mask in masks):
            result[field]=None;statuses[field]='PRIVACY_RESTRICTED'
        else:statuses[field]='ZERO_DENOMINATOR' if result[field] is None else 'AVAILABLE'
    # Work mix is also a whole-cell observation, never a selectable subpopulation.
    if statuses['assigned']!='AVAILABLE':result['work_mix']=None
    result['statuses']=statuses
    return result
