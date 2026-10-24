"""Trusted local-demo composition. The UI cannot configure paths or principals."""

import json
import os

import duckdb
import streamlit as st

from .etl import ROOT
from .workforce_demo import provision_demo


@st.cache_resource(ttl=3600, show_spinner=False)
def demo_resource():
    return provision_demo()


@st.cache_resource(show_spinner=False)
def _company_resource(generation, token):
    from .company_reporting import CompanyService
    return CompanyService(ROOT/'data/remediation',generation,owner_token=token)


def company_resource():
    """Host paths and expected token are never selected by a browser request."""
    from .metric_governance import deny
    token=os.environ.get('PULSEIQ_OWNER_TOKEN','')
    if os.environ.get('PULSEIQ_LOCAL_OWNER')=='1' and st.get_option('server.address')=='127.0.0.1':
        token=(ROOT/'data/remediation/owner_token.txt').read_text(encoding='utf-8').strip()
    if not token:
        deny('HOST_OWNER_AUTHENTICATION_REQUIRED')
    try:
        generation=json.loads((ROOT/'data/remediation/latest.json').read_text())['generation']
    except (OSError,ValueError,KeyError):
        deny('REPORTING_ARTIFACT_UNAVAILABLE')
    return _company_resource(generation,token)


def local_owner_allowed(address,headers,enabled):
    """Host opt-in PLUS loopback bind; never trust client IP/headers alone.

    The dedicated launcher forces the actual server bind. Reject proxy headers
    and non-loopback Host/Origin even in this mode (including DNS rebinding).
    Never deploy/proxy the local-owner launcher as an external service.
    """
    from urllib.parse import urlsplit
    if not enabled or address!='127.0.0.1':
        return False
    headers={str(k).lower():v for k,v in headers.items()}
    if any(k=='forwarded' or k.startswith('x-forwarded-') for k in headers):
        return False
    def loopback(value):
        try:
            return urlsplit(value if '://' in value else '//'+value).hostname in {'localhost','127.0.0.1','::1'}
        except ValueError:
            return False
    return loopback(headers.get('host','')) and loopback(headers.get('origin',''))


def local_owner_session(service):
    if not local_owner_allowed(st.get_option('server.address'),st.context.headers,
                               os.environ.get('PULSEIQ_LOCAL_OWNER')=='1'):
        return None
    return service.authenticate((ROOT/'data/remediation/owner_token.txt').read_text(encoding='utf-8').strip())


def official_status():
    """Read only quality metadata; never returns official business metric values.

    Even a future ALLOW is insufficient: this app has no production product or
    production identity provider and therefore never opens official reporting.
    """
    try:
        with duckdb.connect(str(ROOT/'data/pulseiq.duckdb'), read_only=True) as con:
            row=con.execute("""SELECT report_json FROM dq.dq_runs
                WHERE mode IN ('load','daily') ORDER BY started_at DESC,dq_run_id DESC LIMIT 1""").fetchone()
        report=json.loads(row[0])
        return dict(gate=report['gate_decision'], counts=report['counts'], reporting='BLOCKED')
    except Exception:
        return dict(gate='UNAVAILABLE', counts={}, reporting='BLOCKED')
