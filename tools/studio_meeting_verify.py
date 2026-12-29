"""Independent ICSI replay. Read the pinned core ZIP from stdin, emit aggregates only."""
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
from math import fsum
from pathlib import Path
import json
import re
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile


ARCHIVE = 'cf4860245b9ca9c9ed11a66e5a74cfea2a99a686a52f7580aa0a6bc2225895a9'
PLAN = '2393c80e9caca589568df31f7f9635797d2671f512210c65f3e6923f537b4b3d'
MODES = ('base', 'context', 'personal', 'full')
QUESTIONS = {'qy': 'closed', 'qw': 'open', 'qo': 'open'}


def require(ok):
    if not ok:
        raise ValueError('Meeting replay failed')


def timed(action):
    try:
        start, end = (Decimal(action.get(k) or '') for k in ('starttime', 'endtime'))
    except InvalidOperation:
        return None
    if not (start.is_finite() and end.is_finite() and start <= end):
        return None
    return start, end


def observations(actions, counts):
    # Same-time starts form a single group. Ambiguous groups can only block a candidate.
    timeline = defaultdict(list)
    for act in actions:
        counts['acts'] += 1
        span = timed(act)
        if span is None:
            counts['invalid_time'] += 1
            continue
        timeline[span[0]].append((span[1], act))
    latest_end = None
    prev = []
    for start, batch in sorted(timeline.items()):
        if len(prev) == len(batch) == 1 and latest_end <= start:
            prev_end, cue = prev[0]
            end, target = batch[0]
            actor = target.get('participant')
            if (actor and cue.get('participant') and actor != cue.get('participant')
                    and start - prev_end <= 5):
                tag = re.split('[.|]', cue.get('type') or '')[-1].partition('^')[0]
                if tag in QUESTIONS:
                    yield start, end, actor, QUESTIONS[tag], target
        latest_end = max(x[0] for x in batch) if latest_end is None else max(
            latest_end, max(x[0] for x in batch))
        prev = batch


def response(tag):
    return int('aa' in re.split('[.|]', tag)[0].split('^'))


def forecast(events, counts):
    history = defaultdict(list)
    candidates = {}
    for start, end, who, kind, target in events:
        if start >= 1200:
            candidates.setdefault((who, kind), target)
        elif end <= 1200:
            if target.get('type'):
                history[who].append((kind, response(target.get('type'))))
            else:
                counts['missing_train'] += 1
    for (who, kind), target in candidates.items():
        own = [v for _,v in history.get(who, ())[-6:]]
        if len(own) < 2:
            continue
        peers = [(k,v) for p in history if p != who for k,v in history[p]]
        same = [v for k,v in peers if k == kind]
        if min(len(same), len(peers) - len(same)) < 2:
            continue
        baseline = Fraction(1 + sum(v for _,v in peers), 2 + len(peers))
        context = Fraction(1 + sum(same), 2 + len(same))
        personal = (sum(own) + 4*baseline)/(4 + len(own))
        full = (sum(own) + 4*context)/(4 + len(own))
        yield who, kind, target, dict(zip(MODES, (baseline, context, personal, full)))


def metrics(records):
    result = {}
    for method in MODES:
        counts = Counter((y, int(p[method] >= Fraction(1, 2))) for _,_,_,y,p in records)
        result[method] = dict(
            brier=fsum(float((p[method]-y)**2) for _,_,_,y,p in records)/len(records),
            matrix=[[counts[a,b] for b in (0,1)] for a in (0,1)])
    return result


def contrast(rows, a, b):
    diff = [float((p[a]-y)**2 - (p[b]-y)**2) for _,_,_,y,p in rows]
    result = dict(delta=fsum(diff)/len(rows))
    for index, name in enumerate(('meeting','speaker')):
        partitions = {row[index] for row in rows}
        omitted = []
        if len(partitions) > 1:
            for excluded in partitions:
                retained = [v for r,v in zip(rows,diff) if r[index] != excluded]
                omitted.append(fsum(retained)/len(retained))
        result[name] = [min(omitted),max(omitted)] if omitted else None
    return result


def summarize(predictions, counts):
    rows = []
    for meeting, who, kind, target, p in predictions:
        if target.get('type'):
            rows.append((meeting, who, kind, response(target.get('type')), p))
    meetings = len({r[0] for r in rows})
    report = dict(archive=ARCHIVE, plan=PLAN, acts=counts['acts'],
                  invalid_time=counts['invalid_time'], missing_train=counts['missing_train'],
                  forecasts=len(predictions), missing_test=len(predictions)-len(rows),
                  n=len(rows), meetings=meetings, speakers=len({r[1] for r in rows}))
    if len(rows) < 20 or meetings < 2 or len({r[3] for r in rows}) < 2:
        return report
    report['models'] = metrics(rows)
    report['questions'] = {}
    for kind in ('closed','open'):
        subset = [r for r in rows if r[2] == kind]
        n = len(subset)
        if n:
            report['questions'][kind] = dict(n=n, observed=sum(r[3] for r in subset)/n,
                predicted={k:float(sum(r[4][k] for r in subset)/n) for k in MODES})
    report['comparisons'] = {
        a+'_'+b:contrast(rows,a,b) for a,b in
        [('full','personal'), ('full','context'), ('context','base')]}
    return report


def audit(raw):
    require(sha256(raw).hexdigest() == ARCHIVE)
    plan = Path(__file__).resolve().parents[1]/'docs/studio/v7/meeting-plan.md'
    require(sha256(plan.read_bytes()).hexdigest() == PLAN)
    meetings = defaultdict(list)
    with ZipFile(BytesIO(raw)) as archive:
        for entry in archive.infolist():
            match = re.fullmatch(r'ICSI/DialogueActs/([^./]+)\.[^/]*xml', entry.filename)
            if match and entry.filename.endswith('.xml'):
                meetings[match[1]].append(entry)
        require(len(meetings) == 75 and sum(map(len,meetings.values())) == 465)
        counts = Counter()
        predictions = []
        for key, entries in meetings.items():
            actions = (node for item in entries
                       for node in ET.fromstring(archive.read(item)).iter('dialogueact'))
            predictions.extend((key,*item) for item in forecast(observations(actions,counts),counts))
    return summarize(predictions,counts)


if __name__ == '__main__':
    try:
        output = audit(sys.stdin.buffer.read(28_000_001))
    except Exception:
        raise SystemExit('Meeting replay failed') from None
    print(json.dumps(output, indent=2, allow_nan=False))
