"""Replay both fixed synthetic checks without any participant material."""
from tools import studio_screen as s

PROBES = 'e32798f317debbe37dc14f27b995573d2df8bab7c5d0e41eddb85a87ab0e8436'
HOLDOUT = 'db46791db3410935a03d56c5505a034fe3a4411e61f932414b88c1aa80c456f2'


def examples(name,key):
    path = s.PLAN.with_name('screen-'+name+'.json')
    s.require(s.sha(path.read_bytes()) == key)
    return s.read(path)


def evaluate(rows, initial):
    counts = dict(tp=0,fp=0,fn=0,tn=0)
    mistakes = []
    for i,row in enumerate(rows,1):
        hits = s.flags(row['text'],s.Evidence([row['evidence']]),initial=initial)
        correct = bool(hits) == row['flag']
        counts[('t' if correct else 'f') + ('p' if hits else 'n')] += 1
        if not correct:
            mistakes.append(i)
    return dict(**counts,n=len(rows),mistakes=mistakes)


def report():
    first = examples('probes',PROBES)
    second = examples('holdout',HOLDOUT)
    texts = [s.words(r['text']) for r in first+second]
    s.require(len(texts) == len(set(texts)))
    return dict(initial=evaluate(first,True), regression=evaluate(first,False),
                holdout=evaluate(second,False), probes=PROBES, second=HOLDOUT,
                tested_version='826c45b22bfb29d4de56646f55b569ccd0f4c67e62df90ba745b94dcd524eb9f', synthetic=True)


if __name__ == '__main__':
    print(s.h.encode(report()).decode())
