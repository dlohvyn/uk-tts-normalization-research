"""Deterministic synthetic context-contrast fixture. No gold TEST changes."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Explicit split assignment by independently authored template family.
# Each family uses the same set of surfaces as its contrast counterparts
# in the same split. No template or surface is reused across splits.
SURFACES = {
    "train": {"integer": ("12", "25", "36", "42", "58", "73", "84", "96"),
              "colon": ("2:30", "3:15", "4:20", "5:40", "6:10", "7:25", "8:35", "9:50"),
              "slash": ("1/2", "2/3", "3/4", "4/5", "5/6", "6/7", "7/8", "8/9")},
    "calibration": {"integer": ("13", "27", "49", "65"),
                    "colon": ("1:45", "4:55", "10:15", "11:20"),
                    "slash": ("1/3", "2/5", "3/7", "4/9")},
    "validation": {"integer": ("16", "23", "47", "61", "79", "82"),
                   "colon": ("1:20", "2:45", "3:55", "8:10", "10:35", "12:50"),
                   "slash": ("1/4", "2/7", "3/8", "5/9", "7/10", "8/11")},
}
# (family, shape, semantic decision, template)
FAMILIES = {
    "train": (
        ("count_books", "integer", "CARDINAL", "У бібліотеці є {s} книжок."),
        ("count_people", "integer", "CARDINAL", "На лекцію прийшли {s} слухачів."),
        ("count_items", "integer", "CARDINAL", "Ми замовили {s} примірників."),
        ("code_entry", "integer", "DIGIT", "Введіть код {s}."),
        ("code_dictation", "integer", "DIGIT", "Продиктуйте цифри {s} по одній."),
        ("code_password", "integer", "DIGIT", "Пароль {s} потрібно прочитати за цифрами."),
        ("clock_meeting", "colon", "TIME", "Зустріч почнеться о {s}."),
        ("clock_display", "colon", "TIME", "На годиннику {s}."),
        ("clock_alarm", "colon", "TIME", "Будильник спрацює о {s}."),
        ("hm_travel", "colon", "DURATION/HM", "Поїздка тривала {s}."),
        ("hm_flight", "colon", "DURATION/HM", "Переліт зайняв {s}."),
        ("hm_work", "colon", "DURATION/HM", "Робоча зміна тривала {s}."),
        ("ms_music", "colon", "DURATION/MS", "Пісня триває {s}."),
        ("ms_sprint", "colon", "DURATION/MS", "Бігун подолав дистанцію за {s}."),
        ("ms_clip", "colon", "DURATION/MS", "Відеокліп має тривалість {s}."),
        ("date_event", "slash", "DATE", "Концерт відбудеться {s}."),
        ("date_booking", "slash", "DATE", "Ми забронювали зал на {s}."),
        ("date_calendar", "slash", "DATE", "У календарі позначено дату {s}."),
        ("fraction_recipe", "slash", "FRACTION", "Додайте {s} склянки води."),
        ("fraction_parts", "slash", "FRACTION", "Використано {s} усього матеріалу."),
        ("fraction_math", "slash", "FRACTION", "Запишіть звичайний дріб {s}."),
        ("unknown_number", "integer", "KEEP", "У полі вказано {s}."),
        ("unknown_clock", "colon", "KEEP", "На екрані з’явилося {s}."),
        ("unknown_slash", "slash", "KEEP", "У записі наведено {s}."),
    ),
    "calibration": (
        ("count_boxes", "integer", "CARDINAL", "На склад привезли {s} коробок."),
        ("code_verification", "integer", "DIGIT", "Прочитайте перевірочний код {s} цифра за цифрою."),
        ("clock_departure", "colon", "TIME", "Потяг вирушає о {s}."),
        ("hm_shift", "colon", "DURATION/HM", "Тривалість чергування становить {s}."),
        ("ms_audio", "colon", "DURATION/MS", "Аудіофрагмент триває {s}."),
        ("date_deadline", "slash", "DATE", "Кінцеву дату подання встановлено на {s}."),
        ("fraction_share", "slash", "FRACTION", "Спожито {s} запасу."),
        ("unknown_integer_cal", "integer", "KEEP", "У документі є значення {s}."),
        ("unknown_colon_cal", "colon", "KEEP", "Тривалість: {s}."),
        ("unknown_slash_cal", "slash", "KEEP", "Позначка у формі: {s}."),
    ),
    "validation": (
        ("count_tickets", "integer", "CARDINAL", "Каса продала {s} квитків."),
        ("count_letters", "integer", "CARDINAL", "Редакція отримала {s} листів."),
        ("code_lock", "integer", "DIGIT", "На замку треба набрати комбінацію {s} за цифрами."),
        ("code_radio", "integer", "DIGIT", "Передайте ідентифікаційний код {s} окремими цифрами."),
        ("clock_arrival", "colon", "TIME", "Літак прибуде о {s}."),
        ("clock_now", "colon", "TIME", "Годинник показує {s}."),
        ("hm_drive", "colon", "DURATION/HM", "Ми були в дорозі {s}."),
        ("hm_lecture", "colon", "DURATION/HM", "Семінар тривав {s}."),
        ("ms_track", "colon", "DURATION/MS", "Музичний трек звучить {s}."),
        ("ms_ad", "colon", "DURATION/MS", "Рекламний ролик тривав {s}."),
        ("date_visit", "slash", "DATE", "Візит заплановано на {s}."),
        ("date_publication", "slash", "DATE", "Публікація запланована на {s}."),
        ("fraction_tank", "slash", "FRACTION", "Бак заповнено на {s} об’єму."),
        ("fraction_pie", "slash", "FRACTION", "Відріжте {s} пирога."),
        ("unknown_integer_val", "integer", "KEEP", "У таблиці залишилося {s}."),
        ("unknown_colon_val", "colon", "KEEP", "У нотатках записано {s}."),
        ("unknown_slash_val", "slash", "KEEP", "На картці надруковано {s}."),
    ),
}


def generate():
    rows = []
    for split, families in FAMILIES.items():
        for family, shape, decision, template in families:
            left, right = template.split("{s}")
            for surface in SURFACES[split][shape]:
                rows.append({"id": f"{family}:{surface}", "split": split,
                             "family": family, "shape": shape,
                             "contrast_group": f"{split}:{shape}:{surface}",
                             "text": left + surface + right,
                             "start": len(left), "end": len(left)+len(surface),
                             "surface": surface, "decision": decision,
                             "format_locale": "en-US" if shape == "slash" else None,
                             "source": "synthetic_template",
                             "review_status": "provisional"})
    validate(rows)
    return rows


def validate(rows):
    ids, family_splits, surface_splits, texts = set(), {}, {}, set()
    groups = {}
    for r in rows:
        if r["id"] in ids or r["text"] in texts:
            raise ValueError("Duplicate record or text")
        ids.add(r["id"])
        texts.add(r["text"])
        if not 0 <= r["start"] < r["end"] <= len(r["text"]) or r["text"][r["start"]:r["end"]] != r["surface"]:
            raise ValueError("Invalid offsets")
        for mapping, key in ((family_splits, r["family"]), (surface_splits, r["surface"])):
            if mapping.setdefault(key, r["split"]) != r["split"]:
                raise ValueError("Cross-split leakage")
        groups.setdefault(r["contrast_group"], set()).add(r["decision"])
    expected = {"integer": {"CARDINAL", "DIGIT", "KEEP"},
                "colon": {"TIME", "DURATION/HM", "DURATION/MS", "KEEP"},
                "slash": {"DATE", "FRACTION", "KEEP"}}
    for key, labels in groups.items():
        if labels != expected[key.split(":")[1]]:
            raise ValueError("Incomplete contrast group")
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "outputs/context-dev-v0.1.jsonl")
    a = p.parse_args()
    rows = generate()
    data = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True)+"\n" for r in rows).encode("utf-8")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_bytes(data)
    print(json.dumps({"counts": dict(Counter(r["split"] for r in rows)),
                      "sha256": hashlib.sha256(data).hexdigest(), "output": str(a.output)}, indent=2))


if __name__ == "__main__":
    main()
