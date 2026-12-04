"""Search across admitted sections. Code is tokenized as plain text."""
import logging
import math
import re
from collections import Counter

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.accounts import DB
from app.encoder import MODEL_ID, encode, section_search_text

router = APIRouter(prefix="/api/catalog")

# Search annotations for the six indexed Python lessons. Keep study text separate.
PYTHON_LESSONS = {
    "ifelse": ("Выбор между двумя действиями по условию. Как проверить равенство, выполнить одну ветвь программы или другую.",
               "if score >= minimum: ... elif ... else: ...; result = a if flag else b"),
    "for_loop": ("Повторить действие несколько раз. Перебрать последовательность чисел в прямом или обратном порядке с заданным шагом.",
                 "for number in range(start, stop, step): ..."),
    "functions": ("Передать аргумент при вызове, получить результат вычисления из функции. Различие вывода на экран и возврата значения.",
                  "def compute(x): return x; None"),
    "lists": ("Хранить коллекцию значений, получить элемент по позиции, добавить в конец и узнать длину.",
              "items = []; items.append(item); items[-1]; len(items)"),
    "inout_and_arithmetic_operations": ("Ввести текст с клавиатуры, присвоить значение переменной и вывести его на экран.",
                                        "name = input(); print(name); count = int(input())"),
    "int_and_float": ("Перевод текста в целое или вещественное число и обратно, ошибки преобразования типов.",
                      "int(text); float(text); str(value); ValueError"),
}
EXAMPLES = {f"https://pythontutor.ru/lessons/{slug}/": pair for slug,pair in PYTHON_LESSONS.items()}

# Alternative descriptions of the learning task, in a beginner's vocabulary.
# Each passage is compared separately so unrelated words cannot dilute the match.
TASK_DESCRIPTIONS = {
    "ifelse": ("Как в программе выполнить разные действия в зависимости от результата проверки?",
               "Одно сообщение для одного случая и другое для остальных. Как выбрать между вариантами?",
               "Как проверить, выполняется ли условие, прежде чем запускать команду?",
               "Как назначить скидку, если покупка дороже заданной суммы, и обычную цену в остальных случаях?"),
    "for_loop": ("Как сделать одно действие много раз, не переписывая команды вручную?",
                 "Как перебрать номера по порядку, задать начало, конец и шаг?",
                 "Нужное число повторений известно заранее. Как организовать их в программе?",
                 "Рисую повторяющиеся фигуры. Как заменить одинаковые строки одной повторяемой командой?"),
    "functions": ("Как вынести одинаковый расчёт в отдельную подпрограмму и использовать её снова?",
                  "Как передавать разные данные в одну и ту же функцию и получать вычисленное значение?",
                  "Как использовать результат вызова дальше в программе вместо его печати?",
                  "Как описать один расчёт и запускать его много раз с разными исходными данными?"),
    "lists": ("Как получить нужный элемент по номеру в упорядоченном наборе значений?",
              "Как положить новую запись в конец списка и посмотреть последнюю запись?",
              "Как хранят несколько предметов вместе и считают количество элементов?",
              "Как устроена нумерация в коллекции и как прочитать значение по его месту в последовательности?"),
    "inout_and_arithmetic_operations": ("Как попросить пользователя что-нибудь ввести с клавиатуры и запомнить введённое?",
                                       "Как вывести сообщение программы на экран и прочитать ответ человека?"),
    "int_and_float": ("Цифры записаны как текст. Как превратить их в число для арифметики?",
                      "Как преобразовать число в текст или прочитать из строки число с дробной частью?"),
}
# Specific operations within a lesson can be closer to a learner's words than its title.
OPERATION_DESCRIPTIONS = {
    "functions": (
        "Вызов с несколькими аргументами: какое переданное значение получит каждый параметр по порядку?",
        "Посылаю пару чисел на вход подпрограммы, а затем забираю рассчитанный ответ в вызывающей программе.",
    ),
    "lists": (
        "Индекс первого элемента равен нулю. Почему номер по порядку на единицу больше индекса?",
        "По какой позиции обратиться к нужной ячейке массива? Как отсчитать элементы от конца списка?",
    ),
    "int_and_float": (
        "Как превратить целое число в строку из цифр и соединить её с текстовой подписью?",
        "Число требуется записать текстом для сообщения. Как поменять тип значения на строковый?",
    ),
}
PROSE_BY_URL = {
    f"https://pythontutor.ru/lessons/{slug}/": (
        tuple((text, 0.12) for text in passages)
        + tuple((text, 0.08) for text in OPERATION_DESCRIPTIONS.get(slug, ()))
    )
    for slug, passages in TASK_DESCRIPTIONS.items()
}

# Match complete identifiers (so 'different' does not contain Python 'if').
CODE_WORDS = frozenset("if elif else for range def return none append len input print int float str valueerror".split())


def code_terms(text):
    identifiers = set(re.findall(r"(?<!\w)[a-zA-Z_]\w*\b", text.lower()))
    terms = identifiers & CODE_WORDS
    if re.search(r"\b[a-zA-Z_]\w*\s*\[\s*(?:-?\d+|[a-zA-Z_]\w*)\s*\]", text):
        terms.add("subscription")
    return terms


def catalog_rows(db):
    return db.execute("""SELECT r.resource_id,r.title,r.description,r.url,p.title AS course,s.encoder,s.vector
        FROM course_sections s JOIN learning_resources r USING(resource_id)
        JOIN learning_resources p ON p.resource_id=s.course_id
        WHERE r.review_status='approved' AND p.review_status<>'rejected' AND r.language='русский'
          AND r.access_type='открытая страница' AND r.url LIKE 'https://%%'
        ORDER BY r.resource_id""").fetchall()


def lexical_scores(query, texts):
    stop_words = set("как что почему это на в с и или из чем для по ли к у я он мне можно выбрать работает".split())
    def bag(value):
        return Counter(t for t in re.findall(r"[а-яёa-z0-9]+", value.casefold()) if t not in stop_words)
    docs = [bag(text) for text in texts]
    frequencies = Counter(term for doc in docs for term in doc)
    def weighted(doc):
        return {t: n * (1 + math.log((1 + len(docs)) / (1 + frequencies[t]))) for t,n in doc.items()}
    terms = weighted(bag(query))
    norm = math.sqrt(sum(v*v for v in terms.values()))
    scores = []
    for doc in docs:
        weights = weighted(doc)
        divisor = norm * math.sqrt(sum(v*v for v in weights.values()))
        scores.append(sum(v * weights.get(t,0) for t,v in terms.items()) / divisor if divisor else 0)
    return np.array(scores)


def search_scores(query, rows):
    summaries = [section_search_text(r["title"],r["description"] or "") for r in rows]
    examples = [EXAMPLES.get(r["url"]) for r in rows]
    query_terms = code_terms(query)
    matches = []
    for example in examples:
        terms = code_terms(example[1]) if example else set()
        matches.append(len(query_terms & terms) / max(len(query_terms), 1))
    # The catalog contains several sections on the same lecture URL.
    # Match the comparator notation to the section that explains its sign.
    if re.search(r"(?<!\w)r\s*[-−–]\s*y(?!\w)", query, re.I):
        for i, row in enumerate(rows):
            if "принцип обратной связи" in row["title"].casefold():
                matches[i] = 1
    if rows and all(r["encoder"] == MODEL_ID and r["vector"] for r in rows):
        try:
            vector = encode(query)
            scores = np.asarray([r["vector"] for r in rows]) @ vector
            for i, example in enumerate(examples):
                if example:
                    prefix = f"{rows[i]['title']}. Python. "
                    extra = encode(prefix + example[0])
                    scores[i] = max(scores[i], float(extra @ vector) - 0.04)
                    if not query_terms:
                        for passage, penalty in PROSE_BY_URL.get(rows[i]["url"], ()):
                            # The title adds subject context to otherwise ambiguous learner requests.
                            similarity = (float(encode(passage) @ vector) + float(encode(prefix + passage) @ vector)) / 2
                            scores[i] = max(scores[i], similarity - penalty)
            return "semantic", scores + 0.55 * np.array(matches)
        except Exception as exc:
            # ONNX Runtime uses its own exception classes for missing or invalid models.
            logging.getLogger("remi").warning("Модель поиска недоступна: %s", type(exc).__name__)
    texts = [f"{summary} {' '.join(pair)}" if pair else summary for summary,pair in zip(summaries,examples)]
    return "lexical", lexical_scores(query, texts) + 0.55 * np.array(matches)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=512)


@router.post("/search")
def search(data: SearchRequest, db=DB):
    query = data.query.strip()
    if not any(ch.isalnum() for ch in query):
        raise HTTPException(422, "Введите вопрос или фрагмент кода.")
    rows = catalog_rows(db)
    if not rows:
        return {"mode": "empty", "items": []}
    mode, scores = search_scores(query, rows)
    threshold = 0.43 if mode == 'semantic' else 0.12
    order = np.argsort(-scores, kind="stable")[:5]
    return {"mode":mode, "items":[{key:rows[i][key] for key in ("title","course","url","description")}
                                  for i in order if scores[i] >= threshold]}
