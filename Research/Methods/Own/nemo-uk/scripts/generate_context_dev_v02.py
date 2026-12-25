"""Context DEV v0.2: evidence-aware template contrasts, provisional labels.

Keep v0.1 unchanged. More context families, fewer numeric repetitions.
No independent TEST or protected-invalid corrections.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from generate_context_dev import ROOT, validate, generate as generate_v1

SURFACES = {
    "train": {"integer": ("15","17","19"), "colon": ("1:05","2:10","3:20"),
              "slash": ("1/5","2/9","3/10")},
    "calibration": {"integer": ("26","28"), "colon": ("4:15","5:25"),
                    "slash": ("1/6","4/11")},
    "validation": {"integer": ("38","39"), "colon": ("6:20","7:40"),
                   "slash": ("2/11","5/12")},
}
# Every row is a proposed context family; evidence is metadata, not input.
# "explicit": a stated interpretation/convention. "contextual": semantic
# evidence (e.g. quantity noun). "underdetermined": no unique reading.
FAMILIES = {
"train": (
    ("integer","CARDINAL","contextual","До колекції додали {s} експонатів."),
    ("integer","CARDINAL","contextual","У відділенні працюють {s} консультантів."),
    ("integer","CARDINAL","explicit","Загальна кількість заявок становить {s}."),
    ("integer","CARDINAL","contextual","Після перевірки залишилося {s} документів."),
    ("integer","DIGIT","explicit","Промовте кожну цифру послідовності {s} окремо."),
    ("integer","DIGIT","explicit","Номер {s} озвучуйте поцифрово."),
    ("integer","DIGIT","explicit","Передайте {s} як послідовність окремих цифр."),
    ("integer","DIGIT","explicit","Диктування пароля {s} виконується цифра за цифрою."),
    ("colon","TIME","contextual","Початок сеансу призначено на {s}."),
    ("colon","TIME","explicit","Час доби за місцевим годинником — {s}."),
    ("colon","TIME","contextual","Ефір розпочався о {s} ранку."),
    ("colon","TIME","explicit","Позначення {s} вказує час початку, а не тривалість."),
    ("colon","DURATION/HM","explicit","Тривалість ремонту {s} записано в годинах і хвилинах."),
    ("colon","DURATION/HM","explicit","У табелі {s} означає години та хвилини роботи."),
    ("colon","DURATION/HM","explicit","Для часу в дорозі використано запис годин і хвилин: {s}."),
    ("colon","DURATION/HM","explicit","Сумарний час очікування {s} подано як години, потім хвилини."),
    ("colon","DURATION/MS","explicit","Час відтворення {s} наведено у хвилинах і секундах."),
    ("colon","DURATION/MS","explicit","У протоколі забігу {s} означає хвилини та секунди."),
    ("colon","DURATION/MS","explicit","Таймер записує хвилини перед двокрапкою, секунди після неї: {s}."),
    ("colon","DURATION/MS","explicit","Хронометраж фрагмента {s} читається у хвилинах та секундах."),
    ("slash","DATE","contextual","Відкриття виставки призначено на {s}."),
    ("slash","DATE","explicit","У полі календарної дати зазначено {s}."),
    ("slash","DATE","contextual","Наступний прийом відбудеться {s}."),
    ("slash","DATE","explicit","Запис {s} позначає місяць і день події."),
    ("slash","FRACTION","contextual","Від загального обсягу відібрали {s} проби."),
    ("slash","FRACTION","explicit","Числовий дріб {s} складається з чисельника та знаменника."),
    ("slash","FRACTION","contextual","На доставку витратили {s} бюджету."),
    ("slash","FRACTION","explicit","Частку цілого виразили дробом {s}."),
    ("integer","KEEP","underdetermined","У записнику бачимо позначення {s}."),
    ("integer","KEEP","underdetermined","Біля прізвища надруковано {s} без пояснення."),
    ("colon","KEEP","underdetermined","Тривалість ремонту становила {s}."),
    ("colon","KEEP","underdetermined","У табелі записано {s} без одиниць вимірювання."),
    ("slash","KEEP","underdetermined","На аркуші є тільки запис {s}."),
    ("slash","KEEP","underdetermined","Поряд із заголовком стоїть {s} без опису поля."),
),
"calibration": (
    ("integer","CARDINAL","contextual","Надійшло {s} запитів від читачів."),
    ("integer","CARDINAL","explicit","Підсумок підрахунку учасників — {s}."),
    ("integer","CARDINAL","contextual","Архів містить {s} фотографій."),
    ("integer","DIGIT","explicit","Озвучте комбінацію {s} окремими цифрами."),
    ("integer","DIGIT","explicit","Запис {s} треба диктувати по одній цифрі."),
    ("integer","DIGIT","explicit","Прочитайте цифри номера {s} без об’єднання в число."),
    ("colon","TIME","contextual","Показ фільму почнеться о {s}."),
    ("colon","TIME","explicit","Місцевий час відправлення — {s}."),
    ("colon","TIME","contextual","Лікар прийматиме пацієнтів з {s} ранку."),
    ("colon","DURATION/HM","explicit","Час монтажу {s} наведений у форматі годин і хвилин."),
    ("colon","DURATION/HM","explicit","У журналі простою {s} перше число означає години, друге — хвилини."),
    ("colon","DURATION/HM","explicit","Скільки годин та хвилин тривав сеанс? Запис: {s}."),
    ("colon","DURATION/MS","explicit","Час уроку {s} виміряно у хвилинах і секундах."),
    ("colon","DURATION/MS","explicit","У цьому відеоплеєрі формат хвилини та секунди; позиція {s}."),
    ("colon","DURATION/MS","explicit","Результат вправи {s} має хвилини перед двокрапкою і секунди після."),
    ("slash","DATE","contextual","Наступний випуск вийде {s}."),
    ("slash","DATE","explicit","Дата реєстрації у форматі місяць і день: {s}."),
    ("slash","DATE","contextual","Квитки дійсні на {s}."),
    ("slash","FRACTION","contextual","Від початкової суми збереглося {s} коштів."),
    ("slash","FRACTION","explicit","Зобразіть частину одиниці дробом {s}."),
    ("slash","FRACTION","contextual","Для досліду взяли {s} розчину."),
    ("integer","KEEP","underdetermined","На дисплеї з’явилося {s} без підпису."),
    ("integer","KEEP","underdetermined","Редактор залишив у тексті позначку {s}."),
    ("colon","KEEP","underdetermined","Час монтажу — {s}, одиниць не вказано."),
    ("colon","KEEP","underdetermined","Сеанс тривав {s}."),
    ("slash","KEEP","underdetermined","У бланку залишили запис {s} без пояснень."),
    ("slash","KEEP","underdetermined","Зображення містить лише символи {s}."),
),
"validation": (
    ("integer","CARDINAL","contextual","Музей отримав {s} нових експонатів."),
    ("integer","CARDINAL","explicit","Кількість повернених замовлень дорівнює {s}."),
    ("integer","CARDINAL","contextual","На полиці зберігаються {s} журналів."),
    ("integer","DIGIT","explicit","Зачитайте {s} так, щоб кожна цифра звучала окремо."),
    ("integer","DIGIT","explicit","Цю комбінацію {s} передавайте поцифрово."),
    ("integer","DIGIT","explicit","У голосовому повідомленні вимовте всі цифри запису {s} послідовно."),
    ("colon","TIME","contextual","Автобус відходить о {s}."),
    ("colon","TIME","explicit","За годинником початок трансляції припадає на {s}."),
    ("colon","TIME","contextual","Крамниця відчиняється о {s} ранку."),
    ("colon","DURATION/HM","explicit","Запис тривалості консультації {s} має формат години та хвилини."),
    ("colon","DURATION/HM","explicit","У звіті {s} означає кількість годин і хвилин роботи."),
    ("colon","DURATION/HM","explicit","Час відтворення довгого запису {s} подано в годинах і хвилинах."),
    ("colon","DURATION/MS","explicit","Тривалість консультації {s} зафіксовано у хвилинах і секундах."),
    ("colon","DURATION/MS","explicit","У звіті про вправу {s} перше число є хвилинами, друге — секундами."),
    ("colon","DURATION/MS","explicit","Час роботи таймера {s} подано як хвилини та секунди."),
    ("slash","DATE","contextual","Заявку можна подати до {s}."),
    ("slash","DATE","explicit","Календарний запис {s} читається як місяць і день."),
    ("slash","DATE","contextual","Доставку перенесено на {s}."),
    ("slash","FRACTION","contextual","Після випаровування залишилося {s} рідини."),
    ("slash","FRACTION","explicit","Позначте звичайний дріб {s} на числовій прямій."),
    ("slash","FRACTION","contextual","На сніданок з’їли {s} порції."),
    ("integer","KEEP","underdetermined","У неназваній колонці таблиці стоїть {s}."),
    ("integer","KEEP","underdetermined","У чернетці є непідписане значення {s}."),
    ("colon","KEEP","underdetermined","Тривалість консультації записано як {s}."),
    ("colon","KEEP","underdetermined","Час відтворення довгого запису — {s}."),
    ("slash","KEEP","underdetermined","На конверті виявили непояснене позначення {s}."),
    ("slash","KEEP","underdetermined","Вирізка закінчується записом {s}, контексту більше немає."),
),
}


def generate():
    rows = []
    for split, families in FAMILIES.items():
        for i, (shape, decision, evidence, template) in enumerate(families, 1):
            family = f"v02-{split}-{i:02d}"
            left, right = template.split("{s}")
            for s in SURFACES[split][shape]:
                rows.append({"id": f"{family}:{s}", "split": split,
                             "family": family, "shape": shape,
                             "contrast_group": f"{split}:{shape}:{s}",
                             "text": left+s+right, "start": len(left),
                             "end": len(left)+len(s), "surface": s,
                             "decision": decision,
                             "format_locale": "en-US" if shape == "slash" else None,
                             "source": "synthetic_template_v02", "review_status": "provisional",
                             "evidence": evidence})
    validate(rows)
    old = generate_v1()
    if {r["text"] for r in old} & {r["text"] for r in rows}:
        raise ValueError("Exact text overlap with v0.1")
    if {r["surface"] for r in old} & {r["surface"] for r in rows}:
        raise ValueError("Surface overlap with v0.1")
    return rows


def review_rows(rows):
    """One review item per context, not one per repeated number."""
    groups = {}
    for r in rows:
        item = groups.setdefault(r["family"], {
            "family": r["family"], "split": r["split"], "shape": r["shape"],
            "decision": r["decision"], "evidence": r["evidence"],
            "template": r["text"][:r["start"]] + "{s}" + r["text"][r["end"]:],
            "format_locale": r["format_locale"], "surfaces": [],
            "review_status": "provisional"})
        item["surfaces"].append(r["surface"])
    return list(groups.values())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT/"outputs/context-dev-v0.2.jsonl")
    p.add_argument("--review-output", type=Path, default=ROOT/"outputs/context-v02-review.jsonl")
    a = p.parse_args()
    rows = generate()
    for path, values in ((a.output, rows),(a.review_output, review_rows(rows))):
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = "".join(json.dumps(r,ensure_ascii=False,sort_keys=True)+"\n" for r in values).encode("utf-8")
        path.write_bytes(raw)
        print(path, len(values), hashlib.sha256(raw).hexdigest())
    print(dict(Counter(r["split"] for r in rows)))


if __name__ == "__main__":
    main()
