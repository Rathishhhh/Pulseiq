"""Explicitly local-only launcher. External deployments must authenticate."""
import argparse
import os
import secrets
import subprocess
import sys

from .etl import ROOT


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8501)
    parser.add_argument('--reuse-credential',action='store_true',
        help='Preserve an existing local owner credential for an authorized verification session')
    args=parser.parse_args()
    if not 1024<=args.port<=65535:
        parser.error('Use a local port between 1024 and 65535')
    parent=ROOT/'data/remediation'
    if not (parent/'latest.json').exists():
        parser.error('Run python -m src.reporting_remediation first')
    # Invalidate previous credentials/cached sessions without touching history.
    if args.reuse_credential:
        if not (parent/'owner_token.txt').is_file() or len((parent/'owner_token.txt').read_text().strip())<32:
            parser.error('An existing valid owner credential is required')
    else:
        pending=parent/'owner_token.pending'
        pending.write_text(secrets.token_urlsafe(32),encoding='utf-8')
        pending.replace(parent/'owner_token.txt')
    env=os.environ.copy()
    env.pop('PULSEIQ_OWNER_TOKEN',None)
    env['PULSEIQ_LOCAL_OWNER']='1'
    raise SystemExit(subprocess.call([sys.executable,'-m','streamlit','run',str(ROOT/'app.py'),
        '--server.address','127.0.0.1','--server.port',str(args.port)],env=env,cwd=ROOT))


if __name__=='__main__':
    main()
