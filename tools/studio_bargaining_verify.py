"""Recount NBER Best Offer timing on every hundredth numeric buyer ID.

See docs/studio/v7/bargaining-plan.md. Only aggregates may leave this process.
This implementation uses the original compressed file, without intermediate files.
"""
from collections import defaultdict
from datetime import datetime
import gzip
import json
import sys

CUTOFF = datetime(2013, 1, 1)
MONTHS = {m: i for i, m in enumerate(
    b'jan feb mar apr may jun jul aug sep oct nov dec'.split(), 1)}


def timestamp(value):
    date, clock = value.strip().split()
    year, month, day = int(date[-4:]), MONTHS[date[-7:-4].lower()], int(date[:-7])
    hour, minute, second = map(int, clock.split(b':'))
    return datetime(year, month, day, hour, minute, second)


def accounts(filename):
    buyers = defaultdict(list)
    # The NBER export has numeric fields and dates, no free-text messages.
    with gzip.open(filename, 'rb') as src:
        header = src.readline().strip().split(b',')
        if len(header) != 16 or [header[i] for i in (1, 2, 7, 8, 10)] != [
                b'anon_thread_id', b'anon_byr_id', b'offr_type_id', b'status_id', b'src_cre_date']:
            raise ValueError
        for line in src:
            buyer = int(line.split(b',', 3)[2])
            if buyer % 100:
                continue
            fields = line.split(b',')
            if len(fields) != 16:
                raise ValueError
            at = timestamp(fields[10])
            kind = int(fields[7])
            # Never use the status of a target or any subsequent turn.
            track = at < CUTOFF and kind == 2 and int(fields[8]) == 7
            buyers[buyer].append((at, int(fields[1]), kind, track))
    return buyers


def summarize(buyers):
    totals = dict(buyers=0, eligible=0, linked=0, unknown=0, late=0, affected=0, affected6=0)
    for moves in buyers.values():
        incoming = sorted((at, thread, track) for at, thread, kind, track in moves if kind == 2)
        past = [e for e in incoming if e[0] < CUTOFF]
        targets = incoming[len(past):]
        if not targets:
            continue
        totals['buyers'] += 1
        days = {at.date() for at, _, _ in past}
        if len(days) < 2 or len(days) != len(past):
            continue
        if len(targets) >= 2 and targets[0][0] == targets[1][0]:
            continue
        totals['eligible'] += 1

        # Keep all kinds of turns, including the initial offer. A different
        # intervening turn makes the link unknown, never skip ahead to type 1.
        threads = defaultdict(lambda: defaultdict(list))
        for at, thread, kind, _ in moves:
            threads[thread][at].append(kind)
        affected = affected6 = False
        for i, (start, thread, track) in enumerate(past):
            if not track:
                continue
            times = threads[thread]
            after = min((time for time in times if time > start), default=None)
            if times[start] != [2] or after is None or times[after] != [1]:
                totals['unknown'] += 1
                continue
            totals['linked'] += 1
            if after >= min(incoming[i+1][0], CUTOFF):
                totals['late'] += 1
                affected = True
                affected6 |= i >= len(past) - 6
        totals['affected'] += affected
        totals['affected6'] += affected6
    return totals


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Expected the path to anon_bo_threads.csv.gz')
    try:
        result = summarize(accounts(sys.argv[1]))
    except (OSError, EOFError, KeyError, IndexError, ValueError, OverflowError):
        raise SystemExit('Cannot verify archive. Check compression, field layout and time format.') from None
    print(json.dumps(result, sort_keys=True))
