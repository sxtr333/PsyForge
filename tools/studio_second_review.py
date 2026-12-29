"""Optional blinded replication of the third rater, never a replacement outcome."""
import argparse
from pathlib import Path
from tools import studio_raters as r
from tools.studio_acts import report

h = r.h


def inputs(root, key, review):
    labels, disputed, book, cases, third = r.primary(root, key)
    original = h.read(root/'review.json')
    r.require(h.digest(original) == review and original['key'] == key)
    r.require(h.digest(labels) == original['primary'] and original['n'] == len(cases))
    job = original['job']
    r.require(job['rater'] == third and len(job['items']) == len(disputed) == original['conflicts'])
    r.require({k for _,k in job['items']} == disputed)
    return labels, disputed, book, cases, job


def issue(root, key, review, fourth):
    labels, disputed, book, cases, job = inputs(root, key, review)
    r.require(disputed, 'Нет спорных случаев')
    others = [row['rater'] for row in labels.values()] + [job['rater']]
    r.require(r.token(fourth).casefold() not in {x.casefold() for x in others})
    absent = ('adjudication.json','labels.json','receipt.json','forecast.json','replica.html',
              'replica.json','replication.json','stability.json')
    r.require(not any((root/name).exists() for name in absent), 'Нужна выдача до ответов арбитров')
    r.require((root/'adjudication.html').read_bytes() == r.render(job, book, cases))
    duplicate = r.packet(fourth, disputed)
    lock = h.write(root/'replication.json', dict(review=review, job=duplicate,
                   version=h.sha(Path(__file__).read_bytes())))
    r.publish(root, 'replica', duplicate, book, cases)
    return lock


def compare(root, key, review, lock, labels_key):
    labels, disputed, book, cases, job = inputs(root, key, review)
    record = h.read(root/'replication.json')
    r.require(h.digest(record) == lock and record['review'] == review)
    r.require(record['version'] == h.sha(Path(__file__).read_bytes()))
    labels['adjudication'] = r.collect(root, 'adjudication', job, book, cases)
    r.require(labels == h.read(root/'labels.json') and h.digest(labels) == labels_key)
    h.basic.check_labels(labels,cases)
    replica = r.collect(root, 'replica', record['job'], book, cases)
    r.require(set(replica['actions']) == disputed and disputed)
    r.require(len({v['rater'].casefold() for v in [*labels.values(), replica]}) == 4)
    result = report(((labels['adjudication']['actions'][k], replica['actions'][k])
                     for k in disputed), r.ACTIONS)
    return h.write(root/'stability.json', dict(disputed=result, n=len(cases), lock=lock,
                   original=labels_key, replica=h.digest(replica), provenance_verified=False,
                   synthetic=h.read(root/'design.json')['synthetic']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    steps = parser.add_subparsers(dest='operation',required=True)
    for name in ('issue','compare'):
        cmd = steps.add_parser(name)
        cmd.add_argument('folder',type=Path)
        cmd.add_argument('--key',required=True)
        cmd.add_argument('--review',required=True)
        if name == 'issue':
            cmd.add_argument('--fourth',required=True)
        else:
            cmd.add_argument('--lock',required=True)
            cmd.add_argument('--labels',required=True)
    a = parser.parse_args()
    if a.operation == 'issue':
        print(issue(a.folder,a.key,a.review,a.fourth))
    else:
        print(compare(a.folder,a.key,a.review,a.lock,a.labels))
