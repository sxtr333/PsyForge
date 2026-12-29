"""Reproduce the NBER chronology audit locally. No download or individual output."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from tools import studio_bargaining_verify as verify

SOURCE = 'f6faeb797a8ed2f0c84d0e3c6e9b82f0ad2bd971df354d57c902b478e757dee9'
PLAN = '83e449dcf437e2ef8dbd939fb351a8aebf9b125a4ca37f38f7ffe8d776bfbc37'
DOCS = Path(__file__).resolve().parents[1]/'docs/studio/v7'
CODE = Path(__file__).with_suffix('.cpp')
KEYS = {'buyers','eligible','linked','unknown','late','affected','affected6'}


def checksum(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def compile_tool(binary):
    subprocess.run(['g++','-O3','-std=c++17','-Wall','-Wextra','-Werror',str(CODE),'-o',str(binary)],
                   check=True)


def scan(binary, archive):
    with subprocess.Popen(['gzip','-dc','--',str(archive)],stdout=subprocess.PIPE) as z:
        result = subprocess.run([str(binary)],stdin=z.stdout,stdout=subprocess.PIPE,check=True)
        if z.wait():
            raise ValueError('Incomplete archive')
    return json.loads(result.stdout)


def report(data, comparison):
    if set(comparison)!=KEYS or any(data['sample'][k]!=v for k,v in comparison.items()):
        raise ValueError('Independent recount disagrees')
    for g in (data['all'],data['sample']):
        if not (g['buyers']==g['ambiguous']+g['few_days']+g['distinct']
                and g['distinct']==g['repeated']+g['eligible']
                and g['linked']==g['before_next']+g['at_next']+g['after_next']
                and g['late']==g['equal']+g['after']<=g['linked']
                and g['affected6']<=g['affected']<=min(g['eligible'],g['late'])
                and max(g['beyond_cut'],g['at_next']+g['after_next'])<=g['late']
                <=g['beyond_cut']+g['at_next']+g['after_next']):
            raise ValueError('Inconsistent timing totals')
    return dict(dataset='NBER w24306 Best Offer',cutoff='2013-01-01',source_sha256=SOURCE,
                plan_sha256=PLAN,scanner_sha256=checksum(CODE),
                verifier_sha256=checksum(Path(verify.__file__)),runner_sha256=checksum(Path(__file__)),
                totals=data,independent_mod100=comparison,accuracy_evaluated=False)


def reproduce(archive):
    if checksum(DOCS/'bargaining-plan.md')!=PLAN or checksum(archive)!=SOURCE:
        raise ValueError('Unexpected plan or archive')
    with TemporaryDirectory() as tmp:
        binary=Path(tmp)/'audit'
        compile_tool(binary)
        data=scan(binary,archive)
    comparison=verify.summarize(verify.accounts(archive))
    if checksum(archive)!=SOURCE:
        raise ValueError('Source changed during recount')
    return report(data,comparison)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    print(json.dumps(reproduce(parser.parse_args().archive),sort_keys=True,indent=2))
