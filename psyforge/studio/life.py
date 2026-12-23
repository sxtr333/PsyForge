"""Synthetic encounters and explicit assumptions. No clinical estimates."""
import random

# Each encounter is public. Recalled material and other people's dispositions are private.
SCENES = [
    ("Сотрудник назвал две разные даты встречи.", "Сотрудник", "Какая из двух дат верна?", "Назовите одну дату. Сейчас же.", "Проверю расписание.", "D05"),
    ("Наставник опаздывает на встречу.", "Наставник", "Что вас задержало?", "Вы обязаны приходить вовремя.", "Расскажу, что произошло.", "D05"),
    ("Мать просит не звонить ей до вечера.", "Мать", "Когда будет удобно поговорить?", "Нет, мы поговорим сейчас.", "Смогу вечером.", "D02"),
    ("Сотрудник отклонил просьбу о выходе.", "Сотрудник", "Какие условия нужно выполнить?", "Пересмотрите решение немедленно.", "Давайте обсудим условия.", "D07"),
    ("Отец прерывает трудный разговор.", "Отец", "Мы сможем вернуться к разговору?", "Выслушай меня до конца!", "Мне нужно время.", "D02"),
    ("Коллега просит исправить ошибку в общем отчёте.", "Коллега", "Покажешь, где я ошибся?", "Сначала исправь свои ошибки.", "Давай сверим записи вместе.", "D03"),
    ("Отец сам предложил встретиться и не пришёл.", "Отец", "Что произошло?", "Объясни прямо сейчас!", "Не рассчитал время.", "D06"),
    ("Мать предлагает решить за Энди, где ему жить.", "Мать", "Расскажешь, что тебя беспокоит?", "Не обсуждай мою жизнь!", "Я переживаю за тебя.", "D02"),
    ("Наставник даёт Энди выбор между двумя задачами.", "Наставник", "Чем отличаются задачи?", "Выберите за меня и скажите точно.", "Объясню обе.", "D07"),
    ("Коллега не готов подменить Энди в выходной.", "Коллега", "Можем поискать другой день?", "Ты должен согласиться.", "Посмотрю своё расписание.", "D07"),
    ("Сотрудник сообщает, что нашёл потерянное письмо.", "Сотрудник", "Где оно было?", "Покажите немедленно.", "Оно оказалось в другом отделе.", "D05"),
    ("Наставник замечает, что Энди перебил его.", "Наставник", "Что вы хотели договорить?", "Сначала выслушайте меня!", "Я хотел уточнить договорённость.", "D03"),
]
# Labels are modelling choices. Only the public event goes into another role's context.
ANCHORS = {
    "D02": "Вспоминаю, как мать пыталась меня защитить.",
    "D03": "Раньше я отрицал свою ответственность.",
    "D05": "Задержка встречи вызывала у меня гнев.",
    "D06": "Вспоминаю, как ждал возвращения отца.",
    "D07": "Боюсь потерять контроль, когда от меня чего-то требуют.",
}
PEOPLE = {
    "Отец": ("Не задерживаться в тяжёлом разговоре.", 37, 12),
    "Мать": ("Сохранить контакт и право на своё время.", 62, 4),
    "Сотрудник": ("Соблюсти договорённость и правила.", 50, 0),
    "Наставник": ("Понять, готов ли Энди обсуждать разногласие.", 54, 2),
    "Коллега": ("Разделить ответственность за общую работу.", 48, 6),
}


def calendar(seed, count, situations):
    """Shuffle complete blocks independently of method and duration."""
    deck = random.Random(seed+6587)
    noise = random.Random(seed+2471)
    order = []
    while len(order) < count:
        block = list(range(len(situations)))
        deck.shuffle(block)
        if order and len(block)>1 and order[-1]==block[0]:
            block[0],block[1]=block[1],block[0]
        order.extend(block)
    result = []
    date = 1
    for i in order[:count]:
        gap = noise.randint(1,7)
        result.append(dict(index=i, date=date, gap=gap, load=noise.randint(8,55),
                           noise=noise.randint(-24,24), impulse=noise.random(),
                           background=noise.randint(-16,16), social=noise.random()))
        date += gap
    return result


def contact(who):
    goal, trust, sensitivity = PEOPLE.get(who, ("Прояснить ситуацию.",50,0))
    return dict(goal=goal, trust=trust, sensitivity=sensitivity, history=[], emotion="спокойствие")


def respond(other, action, roll):
    """Uses the communicated action and the other role's history only."""
    resistance = (50-other["trust"]+other["sensitivity"])/100
    if action==3:
        return 3
    if action==1:
        return 3 if roll < resistance else 1
    if action==2:
        return 2
    return 2 if roll < resistance else 0


def reconstruct(variant):
    # The same case under three hypotheses, no facts added to the dossier.
    return dict(label=["Ожидает поддержки","Смешанные ожидания","Ожидает подвоха"][variant+1],
                distrust=48+variant*16, autonomy=56+variant*9,
                needs=["право выбора","признание","безопасность близких"],
                evidence=["D02","D03","D05","D06","D07"])


def adapt(client, reaction, decision, clip):
    client["distrust"]=clip(.94*client["distrust"]+3+[-6,5,0,4][reaction])
    client["autonomy"]=clip(.92*client["autonomy"]+4+[1,-5,4,-2][decision])
