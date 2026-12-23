"""One pre-registered follow-up, using the active Studio queue. No automatic retries of POST."""
from http.client import HTTPConnection
from pathlib import Path
import json
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
JOBS=ROOT/'runs/studio/jobs'
REPORTS=ROOT/'docs/studio/v7'
FIRST="7248c29947b44d1386179b0bfdf42657"
SETTINGS=dict(seed=73000,variant=0,count=4,baseline=1,cadence=1,followup=1,
              window='после',endpoint='strain',repeats=10,order='discover')


def queue(body=None):
    connection=HTTPConnection('127.0.0.1',8734,timeout=60)
    try:
        connection.request('POST' if body else 'GET','/jobs',json.dumps(body) if body else None,
                           {'Content-Type':'application/json'})
        response=connection.getresponse()
        data=json.load(response)
        if response.status!=200:
            raise RuntimeError(data)
        return data
    finally:
        connection.close()


def wait_for(key):
    previous=None
    while True:
        task=next(t for t in queue() if t['id']==key)
        if task['state']=='done':
            subprocess.run([sys.executable,'-m','tools.studio_cycle_audit',
                            str(JOBS/(key+'.json')),str(REPORTS)],cwd=ROOT,check=True)
            return task
        if task['state']!='running':
            raise SystemExit('Queue stopped: '+task['state'])
        if previous!=task['done']:
            previous=task['done']
            print(key,previous,task['total'],task.get('status'),flush=True)
        time.sleep(30)


def next_cycle(first,tasks):
    if (first['params']!=SETTINGS or first['model']!='qwen2.5:14b-instruct' or
        first['id']!=FIRST or first['state']!='done'):
        raise ValueError('Different protocol')
    settings=dict(SETTINGS,seed=73020)
    for task in tasks:
        p=task['params']
        if p.get('prior',{}).get('parent')==FIRST and p.get('seed')==73020:
            if any(p.get(k)!=v for k,v in settings.items()) or task['digest']!=first['digest']:
                raise ValueError('Changed continuation')
            return task
        if task['series'] and p['seed']<73040 and p['seed']+2*p['repeats']>73020:
            raise ValueError('Seed range already in use')
    return queue(dict(settings,parent=FIRST,series=True,model=first['model']))


if __name__=='__main__':
    first=wait_for(FIRST)
    second=next_cycle(first,queue())
    print('Follow-up',second['id'],flush=True)
    wait_for(second['id'])
