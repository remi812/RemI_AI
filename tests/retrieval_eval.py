"""Evaluate full catalogue ranks and the results returned by the search API."""
import argparse
import csv
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.catalog_search import PROSE_BY_URL, TASK_DESCRIPTIONS, catalog_rows, lexical_scores, router, search_scores
from app.encoder import MODEL_ID, encode, section_search_text
from app.pilot_db import open_database

# Labels refer to independently inspected section titles. Fixed before the first run.
SIGN = "1.2.3. Принцип обратной связи"
OPEN = "1.2.1. Принцип разомкнутого управления"
INTRO = "Введение перед первой лекцией"
SUM = "Как найти производную? Правило суммы"
LIMIT = "Пределы функций. Примеры решений"
FOR = "Цикл for. Функция range"
IF = "Условия. Операторы сравнения"
INPUT = "Ввод и вывод данных"
LABELS = [
    ("Как узнать знак рассогласования, если фактическая температура выше требуемой?", {SIGN}),
    ("Что подаётся на вход регулятора при вычитании показаний датчика из уставки?", {SIGN}),
    ("Как отличить нагрев по расписанию от термостата?", {OPEN,INTRO}),
    ("Полив включается на пять минут. Замкнут ли такой контур по влажности?", {OPEN,INTRO}),
    ("Как дифференцировать несколько слагаемых с постоянными коэффициентами?", {SUM}),
    ("Найти наклон касательной к графику полинома в точке", {SUM}),
    ("К чему приближается частное при стремлении аргумента к заданному числу?", {LIMIT}),
    ("Как вычислять пределы функций подстановкой?", {LIMIT}),
    ("Сколько проходов сделает for по диапазону с шагом три?", {FOR}),
    ("Правая граница range включается при переборе?", {FOR}),
    ("Как выполнить одну команду при истинном сравнении и другую в противном случае?", {IF}),
    ("Как превратить строку из input в целое число?", {INPUT}),
    ("Как узнать результат функции по формуле при заданном аргументе?", {"Понятие функции и способы её задания"}),
    ("Как перенести слагаемые и найти неизвестное в равенстве?", {"Линейное уравнение с одной переменной"}),
    ("Как перейти от текстовой задачи к уравнению с неизвестным?", {"Решение задач с помощью линейных уравнений"}),
    ("Какие значения нельзя подставлять вместо x под корнем и в знаменателе?", {"Свойства функций · Область определения"}),
    ("Как сложить четверть и три восьмых?", {"Арифметические действия с дробями"}),
    ("Что связывает скорость в данный момент с законом движения?", {"Физический смысл производной"}),
    ("Как восстановить функцию по её производной?", {"Неопределённый интеграл · Табличные примеры"}),
    ("Что нужно вычесть после подстановки верхней и нижней границ интегрирования?", {"Определённый интеграл · Формула Ньютона — Лейбница"}),
    ("Как определить порядок уравнения с неизвестной функцией и её производными?", {"Дифференциальные уравнения первого порядка · Введение"}),
    ("Зачем указывать return при определении функции в Python?", {"Функции · Параметры и возвращаемое значение"}),
    ("Как узнать, какой элемент будет последним после append?", {"Списки · Индексация, длина и добавление"}),
    ("Как найти отношение изображений выхода и входа звена?", {"3.3. Передаточная функция"}),
    ("Как объединить два блока, если выход первого соединён со входом второго?", {"Лекция 4 · Последовательное соединение звеньев"}),
    ("Чем определяется быстрота отклика инерционного звена?", {"5.2.3. Инерционное звено первого порядка"}),
    ("Как судить о затухании по расположению полюсов?", {"Лекция 8 · Расположение корней и устойчивость"}),
]


def evaluate(cases=LABELS, *, compare_previous=False):
    if not os.getenv("PGDATABASE","").endswith("_demo"):
        raise ValueError("Для измерений укажите отдельную базу *_demo.")
    with open_database() as db:
        rows = catalog_rows(db)
    assert rows and all(r["encoder"]==MODEL_ID and r["vector"] for r in rows),"Сначала индексируйте допущенные разделы."
    titles = [r["title"] for r in rows]
    docs = [section_search_text(r["title"],r["description"]) for r in rows]
    vectors = np.asarray([r["vector"] for r in rows])
    scores = {"MiniLM":[],"TF-IDF":[], "Catalog":[]}
    if compare_previous:
        scores["CatalogBeforeProse"] = []
        scores["CatalogBeforeFocus"] = []
        prior_passages = {f"https://pythontutor.ru/lessons/{slug}/": [(text, 0.12) for text in texts]
                          for slug, texts in TASK_DESCRIPTIONS.items()}
    scores["API"] = []
    api = FastAPI()
    api.include_router(router)
    with TestClient(api) as client:
        for query,labels in cases:
            assert labels <= set(titles),labels
            mode,catalog = search_scores(query,rows)
            assert mode == "semantic", "Для сравнения требуется работающая локальная модель."
            methods = [("MiniLM",vectors@encode(query)),("TF-IDF",lexical_scores(query,docs)),("Catalog",catalog)]
            if compare_previous:
                with patch.dict(PROSE_BY_URL, clear=True):
                    _, previous = search_scores(query, rows)
                methods.append(("CatalogBeforeProse",previous))
                with patch.dict(PROSE_BY_URL, prior_passages, clear=True):
                    _, previous = search_scores(query, rows)
                methods.append(("CatalogBeforeFocus",previous))
            for name,sim in methods:
                ranked = np.argsort(-np.array(sim),kind="stable")
                rank = next(i for i,idx in enumerate(ranked,1) if titles[idx] in labels)
                scores[name].append(rank)
                if rank!=1: print(name,query,"→",titles[ranked[0]],"| ранг",rank)

            response = client.post("/api/catalog/search", json={"query": query})
            response.raise_for_status()
            payload = response.json()
            if payload["mode"] != mode:
                raise RuntimeError(f"Режим API {payload['mode']!r} не совпадает с режимом Catalog {mode!r}.")
            api_rank = next((i for i, item in enumerate(payload["items"], 1) if item["title"] in labels), None)
            scores["API"].append(api_rank)
    print(len(rows),"разделов,",len(cases),"запросов")
    for name,ranks in scores.items():
        hits = [f"Hit@{k} {sum(rank is not None and rank <= k for rank in ranks)}/{len(ranks)}" for k in (1, 5, 10)]
        mrr = np.mean([1 / rank if rank is not None else 0 for rank in ranks])
        mrr_label = "MRR@5" if name == "API" else "MRR"
        print(name, *hits, mrr_label, round(mrr, 3))

    return scores


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare-previous", action="store_true", help="Also rank without learner-task passages.")
    group = parser.add_mutually_exclusive_group()
    editions = {"holdout":"2026-11-30", "december":"2026-12-01",
                "prose":"2026-12-01_prose", "focus":"2026-12-01_focus"}
    for flag, suffix in editions.items():
        group.add_argument("--"+flag, dest="edition", action="store_const", const=suffix,
                           help=f"Use retrieval_holdout_{suffix}.tsv.")
    args = parser.parse_args()
    if args.edition:
        edition = args.edition
        path = Path(__file__).with_name(f"retrieval_holdout_{edition}.tsv")
        with path.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        queries = [r["query"] for r in rows]
        prior = {q for q,_ in LABELS}
        chronology = list(editions.values())
        for earlier in chronology[:chronology.index(edition)]:
            with path.with_name(f"retrieval_holdout_{earlier}.tsv").open(encoding="utf-8") as previous:
                prior.update(row["query"] for row in csv.DictReader(previous, delimiter="\t"))
        assert len(set(queries)) == len(rows) and set(queries).isdisjoint(prior)
        cases = [(r["query"], {r["expected_title"]}) for r in rows]
        ids = [r["id"] for r in rows]
    else:
        cases = LABELS
        ids = list(range(1, len(cases)+1))
    scores = evaluate(cases,compare_previous=args.compare_previous)
    print("ID", *scores, sep="\t")
    for row in zip(ids,*scores.values(),strict=True):
        print(*("-" if value is None else value for value in row), sep="\t")

