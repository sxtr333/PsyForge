"""Steward-side Cornell CaSiNo conversion. Consume ZIP from stdin only."""
from collections import defaultdict, Counter
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile

from tools import studio_casino as protocol

RELEASE = "71448281f192ffcecfa05877e0aecb0b2f7c68db763b8cf8dc5f9d1010ece387"


def ordered(rows):
    by_previous = {}
    seen = set()
    for row in rows:
        previous = row["reply-to"]
        protocol.require(previous not in by_previous and row["id"] is not None
                         and row["id"] not in seen, "Неоднозначная цепочка")
        seen.add(row["id"])
        by_previous[previous] = row
    key = None
    while key in by_previous:
        item = by_previous.pop(key)
        yield item
        key = item["id"]
    protocol.require(not by_previous, "Разрыв цепочки")


def normalize(speakers, conversations, rows, salt):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["conversation_id"]].append(row)
    protocol.require(set(grouped)==set(conversations), "Неполный список бесед")
    stats = Counter()
    pairs = []
    for cid, turns in grouped.items():
        labels = defaultdict(list)
        members = {}
        for turn in ordered(turns):
            meta = turn["meta"]
            who = turn["speaker"]
            role = meta["speaker_internal_id"]
            protocol.require(members.setdefault(role,who)==who, "Смена участника")
            if meta.get("data") is not None or meta.get("issue2youget") is not None:
                stats["system"] += 1
                continue
            annotation = meta.get("annotations")
            protocol.require(annotation is None or isinstance(annotation,str), "Тип разметки")
            stats["annotated_turns"] += int(annotation is not None)
            labels[who].append(annotation)
        protocol.require(set(members)=={"mturk_agent_1","mturk_agent_2"}
                         and len(set(members.values()))==2, "Неверная пара")
        available = [a is not None for series in labels.values() for a in series]
        if not any(available):
            stats["unannotated"] += 1
            continue
        if not all(available):
            stats["partial"] += 1
            continue
        stats["complete"] += 1
        if any(speakers[w]["meta"]["personality"]["svo"]=="unclassified"
               for w in members.values()):
            stats["unclassified"] += 1
            continue
        pair = []
        for role, who in members.items():
            traits = speakers[who]["meta"]["personality"]
            order = conversations[cid]["meta"]["participant_info"][role]["value2issue"]
            pair.append(dict(id=protocol.digest(salt,"speaker",who),
                             svo=traits["svo"],big_five=traits["big-five"],
                             priorities=[order[k].lower() for k in ("High","Medium","Low")],
                             self_need=["self-need" in {s.strip().lower() for s in a.split(",")}
                                        for a in labels[who]]))
        pairs.append(dict(id=protocol.digest(salt,"dialogue",cid),speakers=pair))
    return pairs, dict(stats)


def extract(raw,salt):
    protocol.require(hashlib.sha256(raw).hexdigest()==RELEASE,"Неверная версия Cornell")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        speakers = json.loads(archive.read("casino-corpus/speakers.json"))
        conversations = json.loads(archive.read("casino-corpus/conversations.json"))
        rows = [json.loads(line) for line in archive.read("casino-corpus/utterances.jsonl").splitlines()]
    protocol.require((len(speakers),len(conversations),len(rows))==(846,1030,14297),
                     "Изменился объём выпуска")
    pairs, stats = normalize(speakers,conversations,rows,salt)
    protocol.require(stats["annotated_turns"]==4615 and stats["complete"]==393
                     and stats["partial"]==3 and stats["unannotated"]==634, "Изменилось покрытие")
    return pairs, stats


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved", required=True, action="store_true")
    parser.add_argument("--replay-key",type=Path,help="Use the original private key to reproduce the split")
    args=parser.parse_args()
    os.umask(0o077)
    root = Path(tempfile.mkdtemp(prefix="pf-cornell-",dir="/tmp"))
    private = root/"private"
    private.mkdir(mode=0o700)
    # A stable random pseudonymisation key is chosen before reading any data.
    key = args.replay_key.read_bytes() if args.replay_key else os.urandom(32)
    protocol.require(len(key)==32, "Неверная длина ключа")
    (private/"salt").write_bytes(key)
    print(root, hashlib.sha256(key).hexdigest(),flush=True)
    pairs, stats = extract(sys.stdin.buffer.read(),key.hex())
    plans, review = protocol.prepare(dict(approved=args.approved,annotated=True,synthetic=False,
                                          release=RELEASE,dialogues=pairs))
    audit = dict(corpus=stats,retained=len(pairs),excluded=review["excluded"],
                 train=review["train"],test=review["test"],release=RELEASE,
                 salt_commitment=hashlib.sha256(key).hexdigest())
    print(json.dumps(audit,sort_keys=True))
    protocol.write(private/"review.json",review)
    protocol.write(root/"audit.json",audit)
    for arm in protocol.ARMS:
        folder = root/arm
        folder.mkdir(mode=0o700)
        protocol.write(folder/(arm+".json"),plans[arm])


if __name__=="__main__":
    main()
