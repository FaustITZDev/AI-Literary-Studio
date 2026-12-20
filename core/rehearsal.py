import json,re
from .storage import get_scene
def example_outline(p, ru):
    premise=(p["idea"] or p["title"]).strip()[:250]
    if ru:
        table=[
         ("1","1. Письмо","Конверт без печати","Реставратор","Вход: сверить чужую дату. Помеха: печать сорвана. Выбор: сохранить конверт вместо доклада. Последствие: о находке знает один свидетель.",5),
         ("1","1. Письмо","Цена свидетельства","Свидетель","Попросить отложить доклад. Взамен показать квитанцию, но не имя отправителя. Реставратор обещает искать доказательство, не свидетеля.",4),
         ("1","2. Доказательство","Метка прилива","Реставратор","Сопоставить две даты. Ошибка в книге учёта отдаёт время противнику. Выбор: проверить архив до прилива, хотя след может исчезнуть.",6),
         ("1","2. Доказательство","Открытый реестр","Реставратор","Подтвердить подмену записью. Опубликовать только проверяемое доказательство. В финале тома найдена причина подмены, но автор письма всё ещё неузнаваем.",8),
         ("2","1. Последствие","Чужая подпись","Свидетель","Реестр поставил под угрозу обещание. Свидетель сам называет адресата, но тот предъявляет письмо с другой подписью. Нужно проверить право назвать настоящее имя.",5),
         ("2","1. Последствие","Отсрочка","Реставратор","Отказаться от лёгкого объяснения. Заработать один день, раскрывая собственное участие в подмене учёта. Теперь нужна независимая проверка.",6),
         ("2","2. Выбор","Два доказательства","Свидетель","Сопоставить печать и письмо при адресате. Подтвердить только один вывод и назвать, чего улика не доказывает. Это даёт выбор, кого защитить правдой.",8),
         ("2","2. Выбор","Ответ на письмо","Реставратор","Вместо разоблачительной речи вернуть адресату право отвечать. В финале раскрыта ответственность за подмену и исполнено обещание первому свидетелю.",6)]
    else:
        table=[
         ("1","1. The letter","The unsealed envelope","Conservator","Check an unfamiliar date. The seal is broken. Keep the envelope instead of filing the report; now a single witness knows.",5),
         ("1","1. The letter","The price of witnessing","Witness","Ask for a delay and show the receipt but not the sender's name. Extract a promise: seek evidence, not the witness.",4),
         ("1","2. The evidence","The tide mark","Conservator","Compare two dates. A forged ledger entry gives the opposition time. Choose to verify the record before the trail washes away.",6),
         ("1","2. The evidence","Open register","Conservator","Prove the substitution and publish only the verifiable record. The volume answers how the evidence was switched but not whose letter it is.",8),
         ("2","1. Consequences","A borrowed signature","Witness","The register endangers a promise. Tell the recipient but face a different signature. Establish who can name the sender.",5),
         ("2","1. Consequences","A day's delay","Conservator","Refuse the easy explanation. Buy a day by admitting personal involvement in the record swap. An independent check is now necessary.",6),
         ("2","2. The choice","Two pieces of evidence","Witness","Put envelope and letter together in front of the recipient. Prove only what can be proved and choose whom that truth protects.",8),
         ("2","2. The choice","Reply to the sender","Conservator","Give the recipient the right to answer instead of making a speech. Close the question of responsibility and honour the first promise.",6)]
    out=[]
    for i,(volume,chapter,title,pov,beats,tension) in enumerate(table):
        if i==0:beats+=("\nЗамысел для адаптации примера: " if ru else "\nPremise to adapt the example around: ")+premise
        out.append({"volume":volume,"chapter":chapter,"title":title,"pov":pov,"beats":beats,"tension":tension,"plotline":"Подмена" if ru else "Substitution"})
    return json.dumps({"scenes":out},ensure_ascii=False)

def run(p,c,d):
    ru=c["language"]=="ru";sid=d.get("scene_id")
    s=get_scene(p,sid) if sid else {"text":"","title":p["title"]}
    seed=(p["idea"] or p["title"]).strip()[:320].rstrip(".!?…");role=c["role"];kind=c["kind"]
    if kind == "outline":
        return example_outline(p,ru)
    if kind=="summary":
        sentences=[x.strip() for x in re.split(r"(?<=[.!?…])\s+|\n+",s["text"]) if x.strip()]
        macro=" ".join(sentences[:1])[:450];meso=" ".join(sentences[:3])[:1050]
        empty="Сцена пока пуста." if ru else "The scene is still empty."
        q=["Кто в этой сцене впервые узнаёт новую информацию? Проверьте момент раскрытия вручную." if ru else "Who first learns something here? Verify the reveal against the text by hand."]
        return json.dumps({"macro":macro or empty,"meso":meso or empty,"facts":[],"issues":[],"questions":q},ensure_ascii=False)
    if kind=="canon":
        return json.dumps({"text":"Карточка для заполнения, не установленный факт." if ru else "A card to develop, not an established fact.",
          "facts":[{"title":"Рабочее правило" if ru else "Working rule","body":("Для замысла «"+seed+"» выберите ограничение, которое можно показать в действии. Цена нарушения: [укажите]." if ru else
          "For the premise “"+seed+"”, choose a constraint the reader can see in action. Cost of breaking it: [decide]."),"kind":"world"}],
          "questions":["Кто платит цену?" if ru else "Who pays the price?"]},ensure_ascii=False)
    if kind=="notes":
        if role=="screenwriter":
            return (f"**Цель сцены «{s['title']}».** Герой хочет получить ответ до того, как закроется последняя возможность его проверить.\n\n"
             "1. Вход: выберите предмет, который показывает, почему герой пришёл именно сегодня.\n2. Препятствие: человек, у которого есть ответ, просит об услуге взамен.\n3. Поворот: герой принимает условие или ищет другого свидетеля.\n\n"
             "Стык со следующей сценой: какое обязательство уже нельзя отменить?" if ru else
             f"**Aim of “{s['title']}”.** The viewpoint character wants an answer before the last chance to check it disappears.\n\n"
             "1. Entry: choose an object that explains why the character came today.\n2. Obstacle: the witness demands a favour in return.\n3. Turn: accept the condition or seek another witness.\n\n"
             "Handoff: which obligation can no longer be undone?")
        return (f"**Зерно книги:** {seed}.\n\n**Две дороги.** Герой может сохранить привычную жизнь ценой чужого доверия или проверить догадку, поставив под угрозу собственное обещание. Выберите ту цену, которую читатель сможет увидеть в поступке.\n\n"
           "**Первый эпизод.** Поместите героя перед маленьким решением, которое завтра уже нельзя повторить. Кто первым заметит последствие?" if ru else
           f"**Seed of the book:** {seed}.\n\n**Two paths.** Keep an ordinary life at the cost of someone's trust, or test a suspicion at the risk of breaking a promise. Choose the price the reader can witness in action.\n\n"
           "**Opening beat.** Give the character a small decision they won't be able to repeat tomorrow. Who first notices the consequence?")
    if c.get("passage"):
        ref=c["passage"]
        s={"text":s["text"][ref["start"]:ref["end"]]}
    if role in {"editor","proofreader"} and s["text"].strip():return re.sub(r"[ \t]+([,.;!?])",r"\1",re.sub(r" {2,}"," ",s["text"])).strip()
    q=str(d.get("variant",0));alt=int(q) if len(q)<4 and q.isdecimal() else 0
    if ru:
        opener=["На её стуле лежал ключ. Не тот, которым она каждое утро отпирала мастерскую: у этого ещё пахла маслом бородка.",
          "Сначала она увидела чистый прямоугольник на пыльной полке. Только потом поняла, чего не хватало.",
          "За дверью перестали спорить, как только она вынула записку. Тишина выдала больше, чем слова."][alt%3]
        return opener+f"\n\nНа обороте квитанции чьей-то рукой было написано: «{seed}». Дату исправили вчера. Она разгладила бумагу о стол, словно от этого цифрам можно было вернуть прежний смысл.\n\n— Ты ведь не собираешься туда? — спросил брат.\n\nОна сунула квитанцию ему в ладонь. Пусть в этот раз один из них останется с доказательством."
    opener=["There was a key on her chair. Not the one that opened the workshop every morning: this one's teeth still smelled of cutting oil.",
      "First she noticed the clean rectangle on the dusty shelf. Only then did she realize what was gone.",
      "The argument behind the door stopped as soon as she unfolded the note. The silence gave away more than the voices had."][alt%3]
    return opener+f"\n\nOn the back of the receipt, someone had written: “{seed}.” The date had been corrected yesterday. She smoothed the paper against the table as if that might restore the original figures.\n\n“You're not going there?” her brother asked.\n\nShe pressed the receipt into his palm. This time one of them would stay behind with the evidence."

