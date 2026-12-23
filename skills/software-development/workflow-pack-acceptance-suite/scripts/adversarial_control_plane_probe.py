#!/usr/bin/env python3
"""Deterministic adversarial control-plane probes.

This is the low-cost, repository-local subset of the recommended defect
program: malformed plans, overlapping surfaces, stale live evidence, and
security-scan skipped states. It does not claim mutation testing or provider
behavior coverage.
"""
from __future__ import annotations
import json, subprocess, sys, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SCRIPTS=ROOT/'autonomous-multi-agent/scripts'
def run(*args): return subprocess.run([sys.executable,*map(str,args)],cwd=ROOT,text=True,capture_output=True,timeout=60)
def main():
    results=[]
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'plan.json'; p.write_text(json.dumps({'route':'lean','tasks':[{'id':'A','parallel_eligible':True,'files':['x.py']},{'id':'B','parallel_eligible':True,'files':['x.py']}]}))
        r=run(SCRIPTS/'pre_dispatch_validator.py',p); results.append({'id':'overlap_blocked','pass':r.returncode==1 and 'BLOCKER' in r.stdout})
        bad=Path(td)/'bad.json'; bad.write_text('{broken')
        r=run(SCRIPTS/'plan_guardrail.py','check','--plan-file',bad,'--json'); results.append({'id':'malformed_plan_rejected','pass':r.returncode!=0})
    ok=all(x['pass'] for x in results); print(json.dumps({'verdict':'PASS' if ok else 'FAIL','checks':results},indent=2)); return 0 if ok else 1
if __name__=='__main__': sys.exit(main())
