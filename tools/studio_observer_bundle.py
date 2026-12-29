"""Portable offline observer kit with no participant records or server."""
from hashlib import sha256
from pathlib import Path
import posixpath
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from tools import studio_intake as intake

ROOT=Path(__file__).resolve().parents[1]
TOOLS='chronology swap adaptive action_errors acts overlap quartet forward power screen change disagreement intake holdout memory_control raters person_panel trajectories'.split()
DOCS=('chronology.md chronology-plan.md chronology-demo.json swap.md swap-plan.md swap-demo.json adaptive.md adaptive-plan.md adaptive-demo.json acts.md acts-plan.md acts.json acts-tests.log errors.md errors-plan.md errors.json errors-tests.log '
      'overlap.md overlap-plan.md overlap-tests.log quartet.md quartet-plan.md quartet.json quartet-tests.log '
      'forward.md forward-plan.md forward-demo.json power.md power-grid.json power-plan.md screen.md screen-plan.md screen-followup.md screen-probes.json screen-holdout.json screen-score.json change.md change-plan.md change-demo.json intake.md intake-plan.md intake-demo.json intake-tests.log raters.md raters-plan.md raters-demo.html '
      'disagreement.md disagreement-plan.md disagreement-demo.json '
      'raters-1440.png raters-390.png holdout.md holdout-protocol.md holdout-demo.json '
      'memory-control.md memory-control-plan.md memory-control-demo.json trajectories.md '
      'person-panel.md person-panel-demo.json').split()
INTRO="""# PsyForge · комплект хранителя

Если есть журнал событий с отметками времени, начните с [проверки хронологии](docs/studio/v7/chronology.md).

Для сравнения прежней формулы с обучением по другим семьям доступен [дополнительный прогноз десяти действий](docs/studio/v7/adaptive.md). Закрепите его до основного прогноза.

Если поступок ещё не произошёл, используйте [прогноз до наблюдения](docs/studio/v7/forward.md).

До сбора данных доступна [оценка размера выборки](docs/studio/v7/power.md). Для своей матрицы потребуется NumPy.

Сначала откройте [инструкцию по таблицам](docs/studio/v7/intake.md). Для просмотра учебного примера в браузере откройте [образец формы](docs/studio/v7/raters-demo.html). Он не отправляет ответы на сервер.

**Учебные материалы** в папке «Пример» показывают две истории для обучения и две для проверки. Истории и поступки вымышлены. Храните реальные материалы отдельно, за пределами распакованного комплекта. В папке «Шаблон» находится пустая таблица. Форму для последующих наблюдений с нужными номерами создаёт шаг freeze.

Для работы хранителя требуется Python 3.11 или новее. Используйте команды из корня распакованной папки. Для проверки комплекта без сети и без модели запустите `python3 -m unittest discover -s tests`. Хранителю не нужно устанавливать Studio, Ollama или языковые модели. Расчёт новых прогнозов выполняет отдельный оператор на согласованной версии программы.

Для новых свободно описанных историй до выдачи форм проверьте [пересечение историй](docs/studio/v7/overlap.md). Этот режим включает обычную проверку текста. Не запускайте оба режима поверх одной папки. Сохраните использованную версию комплекта вместе с её контрольной суммой.

[Согласие двух оценщиков](docs/studio/v7/acts.md) можно посчитать после сбора первичных ответов. Если предусмотрена [повторная оценка споров](docs/studio/v7/quartet.md), выдайте дополнительную форму до получения первого решения арбитра. После закрытого расчёта доступны [ошибки по каждому действию](docs/studio/v7/errors.md).

Для наборов с одинаковыми заданиями до выдачи форм рекомендуется [предварительная проверка текста и цепочки разметки](docs/studio/v7/screen.md). Она работает локально для basic и panel.

После разрешения споров хранитель может проверить [чувствительность к сочетаниям оценок](docs/studio/v7/disagreement.md). Можно также проверить [прогноз смены категории](docs/studio/v7/change.md). Для этого заранее включите проверку в протокол.

Два независимых наблюдателя получают только свои [формы](docs/studio/v7/raters.md). Оператор получает только два проверенных файла после [фиксации исходов](docs/studio/v7/holdout.md). Файлы комплекта не шифруются. Условия доступа, согласия и обезличивание проверяет хранитель. Примеры не подтверждают прогнозов на людях.
"""


def check_guide(payload):
    """Every local link and module named by a shipped guide must ship with it."""
    for path,raw in payload.items():
        if not path.endswith('.md'):
            continue
        doc=raw.decode('utf-8')
        for target in re.findall(r'\]\(([^)]+)\)',doc):
            if target.startswith(('https://','http://','#')):
                continue
            name=posixpath.normpath(posixpath.join(posixpath.dirname(path),target.split('#')[0]))
            if name not in payload:
                raise ValueError(f'{path} -> {name}')
        for module in re.findall(r'python3 -m (tools\.studio_\w+)',doc):
            if module.replace('.','/')+'.py' not in payload:
                raise ValueError(f'{path} -> {module}')


def build(destination=None):
    paths=['tools/_engine/studio_holdout.py','tools/studio_pool.py','tools/studio_second_review.py','tools/studio_power_exact.py','tools/studio_screen_check.py','psyforge/__init__.py','tests/__init__.py','tools/studio_raters.html',
           'tools/studio_raters_browser.cjs','tools/studio_casino.py','tools/studio_casino_predict.py']
    paths+=['psyforge/studio/'+k+'.py' for k in
            '__init__ actors life protocols_base space protocols model plan_check empathy course mind'.split()]
    paths+=['psyforge/pf6/'+k+'.py' for k in '__init__ paths archive catalog compare field'.split()]
    paths+=['tools/studio_'+k+'.py' for k in TOOLS]
    paths+=['tests/test_studio_'+k+'.py' for k in TOOLS]
    paths+=['docs/studio/v7/'+k for k in DOCS]
    payload={}
    for path in paths:
        f=ROOT/path
        if f.is_symlink() or not f.resolve().is_relative_to(ROOT):
            raise ValueError(path)
        payload[path]=f.read_bytes()
    # Do not let a user-supplied path or a previous intake become part of this archive.
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as dest:
        example=Path(dest)/'demo'
        intake.template(example,True)
        payload['Пример/истории.csv']=(example/intake.HISTORY).read_bytes()
        payload['Пример/пример.csv']=(example/'пример.csv').read_bytes()
    payload['Шаблон/истории.csv']=intake.table(intake.HEAD,[])
    payload['README.md']=INTRO.encode()
    # Keep external citations and the study text. Studio charts and replay
    # artifacts are only available in the full research distribution.
    for stem in ('twin','dyads'):
        path='docs/studio/v7/'+stem+'.md'
        original=(ROOT/path).read_text(encoding='utf-8')
        note='Справочная версия для хранителя. Графики, протоколы и файлы повтора доступны в полной сборке PsyForge Studio.\n\n'
        body=re.sub(r'\[([^\]]+)\]\((?!https://)[^)]+\)',r'\1',original)
        body=re.sub(r'```[^\n]*\n.*?```', 'Команды доступны в полной сборке Studio.', body, flags=re.S)
        payload[path]=(note+body).encode()
    check_guide(payload)
    out=(destination or ROOT/'dist')/'PsyForge-Observers.zip'
    out.parent.mkdir(exist_ok=True)
    with ZipFile(out,'w') as archive:
        for path,data in sorted(payload.items()):
            info=ZipInfo('PsyForge-Observers/'+path,(2026,12,28,0,0,0))
            info.external_attr=0o100644<<16
            archive.writestr(info,data,compress_type=ZIP_DEFLATED,compresslevel=6)
    key=sha256(out.read_bytes()).hexdigest()
    out.with_suffix('.zip.sha256').write_text(f'{key}  {out.name}\n')
    print(out,out.stat().st_size,key)


if __name__=='__main__':
    build()
