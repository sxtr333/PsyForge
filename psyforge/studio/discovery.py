"""Exploratory paired screening. Training is the only input to new proposals."""
from collections import Counter
from statistics import mean

from . import patterns


def outcome(row, endpoint):
    action, stress, reaction = row
    if endpoint == "strain":
        return stress
    if endpoint == "ruptures":
        return int(reaction == 3)
    return int(action == ("Настаивать" if endpoint == "demands" else "Уйти"))


def learn(db, config):
    """Estimate early vs later deviations relative to a matched conversation.

    Monotherapy observations are proxies for choosing an order, never evidence
    for how that order itself will perform. Each seed has equal weight.
    """
    endpoint = config["endpoint"]
    rows = db.execute("""
        SELECT x.branch,x.seed,x.episode,x.action,x.stress_after,x.reaction,
               c.action,c.stress_after,c.reaction
        FROM observations x JOIN observations c
          ON c.partition=x.partition AND c.seed=x.seed AND c.episode=x.episode AND c.branch=7
        WHERE x.partition='training' AND x.branch<6 AND x.phase='курс'
        ORDER BY x.branch,x.seed,x.episode""")
    groups = [[{}, {}] for _ in range(6)]
    for branch,seed,episode,*values in rows:
        stage = int(episode > config["baseline"] + config["cadence"])
        difference = outcome(values[:3], endpoint) - outcome(values[3:], endpoint)
        groups[branch][stage].setdefault(seed, []).append(difference)
    def summarize(g):
        return dict(n=len(g), observations=sum(map(len,g.values())),
                    delta=round(mean(mean(v) for v in g.values()),6) if g else None)
    changes = patterns.transitions(db.execute("""
        SELECT seed,branch,scenario,episode,phase,action,load FROM observations
        WHERE partition='training' ORDER BY seed,branch,episode"""), 8)
    profiles = [dict(early=summarize(a),late=summarize(b),cycles=changes[i])
                for i,(a,b) in enumerate(groups)]
    if not all(p[s]["n"] == config["repeats"] for p in profiles for s in ("early","late")):
        raise ValueError("Для поиска нужны как минимум две встречи на каждую ветку")
    def rank(i, stage):
        p = profiles[i]
        # Returns describe recurrence, not a favourable or unfavourable outcome.
        return (p[stage]["delta"], i)
    first = min(range(6), key=lambda i: rank(i,"early"))
    second = min((i for i in range(6) if i!=first), key=lambda i: rank(i,"late"))
    ties = [sum(profiles[i][s]["delta"] == profiles[choice][s]["delta"]
                for i in range(6) if s=="early" or i!=first)
            for s,choice in (("early",first),("late",second))]
    return dict(profiles=profiles, proposal=[first,second], ties=ties,
                training_control=changes[7], combination=changes[6])


def continuation(report):
    """Freeze a compact link to the previous result, without importing its data."""
    if not report.get("discovery"):
        raise ValueError("Для продолжения выберите серию с поиском гипотез")
    prior = report["discovery"]["plan"]
    params = report["params"]
    last = report["first"]+params["repeats"]-1
    diffs = [report["estimates"][6]]+report["contrasts"]
    # Replication on the same pair only if every interval favours it.
    replicate = all(x["bounds"] and x["bounds"][1]<0 for x in diffs)
    pair = report["candidate"]
    return dict(parent=report["id"], commitment=report["discovery"]["commitment"],
                parent_fingerprint=report["fingerprint"], through=last,
                cycle=prior["cycle"]+1, previous=pair, contrasts=diffs,
                proposal=pair if replicate else pair[::-1],
                decision="replicate" if replicate else "reverse",
                model_digest=report["model_digest"],engine=prior["engine"],
                settings={k:params[k] for k in ("count","baseline","followup","cadence",
                                               "variant","window","endpoint")})


def validate(config, model_digest, sources):
    from .studies import digest,raw
    if config["count"]-config["baseline"]-config["followup"]<=config["cadence"]:
        raise ValueError("Для поиска нужны как минимум две встречи")
    link=config.get("prior")
    if link and (config["seed"]<=link["through"] or model_digest!=link["model_digest"] or
                 digest(raw(sources))!=link["engine"] or
                 any(config[k]!=v for k,v in link["settings"].items())):
        raise ValueError("Для продолжения нужны новые старты, та же модель, версия и условия")


def freeze(db,config,indices,model_digest,sources):
    from .studies import digest,raw
    training = learn(db,config)
    link = config.get("prior")
    validate(config,model_digest,sources)
    candidate = (link or training)["proposal"]
    plan = dict(cycle=link["cycle"] if link else 1,prior=link,training=training,
                candidate=candidate,config=config,model_digest=model_digest,
                engine=digest(raw(sources)), records=digest(raw(indices)),
                rule="early-late-v1")
    return dict(plan=plan,commitment=digest(raw(plan)))


def check(db,report):
    if report["params"].get("order")!="discover":
        return
    indices = [row for row in report["indices"] if row[0]=="training"]
    record = freeze(db,report["params"],indices,report["model_digest"],report["sources"])
    if report.get("discovery")!=record or report["candidate"]!=record["plan"]["candidate"]:
        raise ValueError("Нарушена фиксация гипотезы")


def followups(comparisons):
    """Compare the candidate to every branch per start, retaining all directions."""
    results=[]
    for i in range(8):
        diffs = [row[6]-row[i] for row in comparisons]
        counts = Counter("higher" if d>0 else "lower" if d<0 else "equal" for d in diffs)
        results.append({k:counts[k] for k in ("higher","equal","lower")})
    return results
