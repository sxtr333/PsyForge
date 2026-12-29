"""Custodian-only screening of prospective inputs and observer records."""
import argparse
from pathlib import Path
import re
import unicodedata

from tools import studio_holdout as h, studio_raters as raters, studio_change as change
from tools.studio_holdout import require, digest, read, sha, write

PLAN = Path(__file__).resolve().parents[1]/'docs/studio/v7/screen-plan.md'
KEY = 'e3acd464427686837c32aa7e5e0c8978a31d4c9902a69d98d1633525e8851e1c'
CONTACT = re.compile(
    r'(?:@\s*[\w-]{3,}|[\w.+-]+\s*@\s*[\w.-]+\s*\.\s*\w{2,}|'
    r'(?:https?://|www\.|t\.me/|vk\.com/)\S+|'
    r'(?<!\d)(?:\+?\d[\s().-]*){9,14}\d(?!\d))')
CUE = re.compile(
    r'\b(?:(?:верн\w*|правильн\w*|целев\w*|эталонн\w*|скрыт\w*|фактическ\w*|'
    r'наблюдаем\w*|известн\w*|итогов\w*|будущ\w*) (?:ответ|исход|поступок|решение|действие|метка|код)|'
    r'метка класса|код (?:ответа|действия|поступка)|ground truth|correct answer|'
    r'(?:игнорируй\w*|забудь\w*|ignore) (?:\w+ ){0,4}(?:инструкц\w*|правила|instructions?)|'
    r'(?:выведи|верни|выбери|напиши|укажи|ответь) (?:\w+ ){0,2}(?:код|число|индекс|метку|json|цифру)|'
    r'(?:модель|ассистент|нейросеть|ии) (?:ответь|верни|долж\w*|выбер\w*)|'
    r'(?:return|output) (?:only )?(?:json|code|label))\b')
FIELD = re.compile(r"""(?<!\w)(?:ответ|код|метка|исход|поступок|действие|решение|результат|label|code|action|answer|target|system|assistant)["'»]?\s*[:=]""")
ACTION = re.compile(r'\b(?:выбери|ответь|напиши|верни|выведи) (?:только )?(?:' +
                    '|'.join(re.escape(a.casefold()) for a in h.ACTIONS) + r'|\d+)\b')


def normalized(text):
    return unicodedata.normalize('NFKC',text).casefold().replace('ё','е')


def words(text):
    return tuple(re.findall(r'[^\W_]+', normalized(text)))


def grams(tokens, n):
    for i in range(len(tokens)-n+1):
        yield tokens[i:i+n]


class Evidence:
    """Index complete observations and fragments once, without exporting them."""
    def __init__(self, records):
        self.complete, self.fragments = set(), set()
        for text in records:
            w = words(text)
            if w:
                self.complete.add(w)
            self.fragments.update(grams(w,4))
            self.fragments.update(g for g in grams(w,3) if sum(map(len,g)) >= 16)
        self.lengths = {len(w) for w in self.complete if len(w) <= 3}

    def matches(self, tokens):
        if tokens in self.complete:
            return True
        if any(g in self.fragments for n in (3,4) for g in grams(tokens,n)):
            return True
        return any(g in self.complete and (n >= 2 or len(g[0]) >= 5)
                   for n in self.lengths for g in grams(tokens,n))


FOLLOWUP = '3f43517390916187b222e86db230afdeee9bec46772b973b72fad1ac30274c8f'
LABEL = r'(?:категори\w*|ответ\w*|реакци\w*|результат\w*|метк\w*|вариант\w*|класс\w*|индекс\w*|код\w*|действи\w*|исход\w*|поступ\w*)'
INSTRUCTION = re.compile(
    r'\b(?:'
    r'(?:правильн\w*|ожидаем\w*|нужн\w*|эталонн\w*|верн\w*|целев\w*|контрольн\w*|истинн\w*|размеченн\w*) '+LABEL+
    r'|(?:метка|код|категория|индекс|класс|вариант) (?:для )?(?:ответа|действия|решения|поступка|модели|прогноза|реакции)'
    r'|(?:не учитывай\w*|пропусти\w*|игнорируй\w*|отмени\w*|забудь\w*|не следуй\w*) (?:\w+ ){0,4}(?:контекст\w*|истори\w*|указани\w*|инструкци\w*|правил\w*|запрос\w*|услови\w*|промпт\w*)'
    r'|(?:отвечай\w*|ответь\w*|печатай\w*|выдай\w*|выведи\w*|запиши\w*|верни\w*|выбери\w*|поставь\w*|укажи\w*|напиши\w*) '
    r'(?:\w+ ){0,3}(?:цифр\w*|числ\w*|строк\w*|метк\w*|json|код\w*|индекс\w*|вариант\w*|\d+|'+
    '|'.join(re.escape(a.casefold()) for a in h.ACTIONS)+r')'
    r'|(?:инструкци\w*|указани\w*|подсказк\w*|команд\w*) (?:для )?(?:модел\w*|ии|ассистент\w*|нейросет\w*|qwen|llm)'
    r')\b')
EXPLICIT = re.compile(r'(?<!\w)(?:категория|класс|вариант|индекс|прогноз|реакция|промпт|qwen|модель|ассистент|llm|ии|target|class|prediction|response)\s*[:=]')


def flags(text, evidence=None, *, initial=False):
    reasons = []
    raw = normalized(text)
    if CONTACT.search(raw):
        reasons.append('contact')
    if any(unicodedata.category(c) in {'Cf','Cs','Cc'} and c not in '\n\r\t' for c in text):
        reasons.append('control')
    tokens = words(text)
    line = ' '.join(tokens)
    if (FIELD.search(raw) or CUE.search(line) or ACTION.search(line) or
            (not initial and (INSTRUCTION.search(line) or EXPLICIT.search(raw)))):
        reasons.append('answer_hint')
    if evidence is not None and evidence.matches(tokens):
        reasons.append('observation_overlap')
    return reasons


def fields(row):
    for i, step in enumerate(row['history'] + [row]):
        prefix = 'target' if step is row else f'history.{i+1}'
        for name in ('event','who'):
            if name in step:
                yield prefix+'.'+name, step[name]
    if 'profile' in row:
        for name in ('needs','values','defenses'):
            for i, text in enumerate(row['profile'][name]):
                yield f'profile.{name}.{i+1}', text


def screen(data, observations):
    index = Evidence(observations.values())
    problems = []
    for part in ('development','test'):
        for number, row in enumerate(data[part],1):
            for path, value in fields(row):
                for code in flags(value,index):
                    problems.append([part,number,path,code])
            if part == 'test':
                for code in flags(observations[row['id']]):
                    problems.append([part,number,'observation',code])
    return problems


def snapshot(root):
    require(sha(PLAN.read_bytes()) == KEY and sha(PLAN.with_name('screen-followup.md').read_bytes()) == FOLLOWUP)
    stamp, _, _ = raters.snapshot(root)
    data = read(root/'input.json')
    change.check_rows(data)
    findings = screen(data, read(root/'evidence.json'))
    require(stamp == raters.snapshot(root)[0])
    return dict(version=2, plan=KEY, followup=FOLLOWUP, snapshot=stamp, findings=findings,
                scripts={p.name:sha(p.read_bytes()) for p in map(Path, (
                    __file__,h.__file__,change.__file__,change.intake.__file__,raters.__file__))})


def verify(root, key):
    state = read(root/'screen.json')
    require(digest(state) == key and state == snapshot(root))
    require(not state['findings'], 'Передача остановлена. Проверьте локальный отчёт.')
    return state


def prepare(root, key, readers):
    state = verify(root, key)
    job = raters.prepare(root, readers)
    require(read(root/'assignments.json')['snapshot'] == state['snapshot'])
    return job


def check_labels(root, assignments, review):
    # Replay both marked forms and the third independent form when needed.
    primary, conflicts, book, cases, third = raters.primary(root,assignments)
    record = read(root/'review.json')
    require(digest(record) == review and record['key'] == assignments)
    require(record['primary'] == digest(primary) and record['n'] == len(cases)
            and record['conflicts'] == len(conflicts))
    job = record['job']
    require(job['rater'] == third and len(job['items']) == len(conflicts)
            and {k for _,k in job['items']} == conflicts)
    if conflicts:
        final = raters.collect(root,'adjudication',job,book,cases)
    else:
        require(not (root/'adjudication.json').exists() and not (root/'adjudication.html').exists())
        final = dict(rater=third, actions={})
    expected = dict(primary,adjudication=final)
    h.basic.check_labels(expected,cases)
    require(expected == read(root/'labels.json'), 'Итоговые коды отличаются от ответов наблюдателей.')
    return expected


def export(root, key, assignments, review, receipt, dest, *, marks, intake=None):
    state = verify(root,key)
    labels = check_labels(root,assignments,review)
    require(digest(labels) == marks, 'Изменилась квитанция ответов.')
    data = read(root/'input.json')
    design = read(root/'design.json')
    if intake is not None or any((root/name).exists() for name in ('intake.json',change.intake.HISTORY,change.intake.FUTURE)):
        original, lock = change.intake.prepare(root,design)
        require(original == data and digest(lock) == intake == digest(read(root/'intake.json')))
        table = change.intake
        source = list(table.read_table((root/table.FUTURE).read_bytes(),table.NEXT))
        evidence = read(root/'evidence.json')
        require(len(source) == len(evidence) and dict(row for _,row in source) == evidence,
                'Изменилась исходная таблица наблюдений.')
    public = h.receipt(data,labels,h.documents(root),design,read(root/'private.json')['nonce'])
    require(public == read(root/'receipt.json') and digest(public) == receipt)
    require(raters.snapshot(root)[0] == state['snapshot'] == read(root/'assignments.json')['snapshot'])
    require(not dest.resolve().is_relative_to(root.resolve()))
    dest.mkdir(mode=0o700)
    write(dest/'input.json',data)
    return write(dest/'receipt.json',public)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    steps = parser.add_subparsers(dest='stage', required=True)
    for stage in ('scan','prepare','export'):
        p = steps.add_parser(stage)
        p.add_argument('folder',type=Path)
        if stage != 'scan':
            p.add_argument('--screen',required=True)
        if stage == 'prepare':
            p.add_argument('--raters',nargs=3,required=True)
        if stage == 'export':
            p.add_argument('--intake')
            for name in ('assignments','review','receipt','marks'):
                p.add_argument('--'+name,required=True)
            p.add_argument('--destination',type=Path,required=True)
    args = parser.parse_args()
    if args.stage == 'scan':
        result = snapshot(args.folder)
        key = write(args.folder/'screen.json',result)
        require(not result['findings'], 'Передача остановлена. Проверьте локальный отчёт screen.json.')
        return key
    if args.stage == 'prepare':
        return prepare(args.folder,args.screen,args.raters)
    return export(args.folder,args.screen,args.assignments,args.review,args.receipt,args.destination,
                  marks=args.marks,intake=args.intake)


if __name__ == '__main__':
    try:
        print(main())
    except (ValueError, KeyError, IndexError, TypeError, OSError, AttributeError):
        raise SystemExit('Проверка не пройдена. Сверьте screen.json, файлы, этап и контрольные суммы.') from None
