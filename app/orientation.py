"""Orientation questions enter subject review when seeded."""
from app.question_formats import choice

# Recommended topic order, with immediate prerequisites. Students may open any topic.
PARENTS = {
    "functions": ["algebra"], "limits": ["functions"], "derivatives": ["limits"],
    "rates": ["derivatives"], "integrals": ["derivatives"],
    "differential-equations": ["derivatives", "integrals"],
    "programming-types": ["programming-variables"], "programming-conditions": ["programming-types"],
    "programming": ["programming-conditions"], "programming-functions": ["programming-variables"],
    "programming-lists": ["programming", "programming-types"],
    "control-signals": ["control-system"], "control": ["control-signals"],
    "control-transfer": ["control-system"], "control-blocks": ["control-transfer"],
    "control-transients": ["control-transfer", "control"],
}

ITEMS = {
    "algebra": choice("Равенство 3x + 2 = 17 верно при каком x?", "3", "5", "7", answer=1),
    "functions": choice("Какие x допустимы для функции 1/(x + 4)?", "Только положительные", "Все, кроме −4", "Все, кроме 4", answer=1),
    "limits": choice("К какому числу приближается 2x + 1, когда x приближается к 3?", "3", "6", "7", answer=2),
    "derivatives": choice("Как меняется наклон графика y = x² при движении от x = 1 к x = 2?", "Возрастает", "Убывает", "Постоянен", answer=0),
    "rates": choice("Координата задана в метрах, время — в секундах. В чём измеряется производная координаты по времени?", "м²", "м/с", "м/с²", answer=1),
    "integrals": choice("Чему равен интеграл постоянной функции f(x) = 3 на отрезке от 1 до 5?", "15", "4", "12", answer=2),
    "differential-equations": choice("В каком равенстве требуется найти функцию по её производной?", "y′ = 2y", "x + 2 = 4", "3² = 9", answer=0),
    "programming-variables": choice("В Python записано n = 8, затем n = n - 3. Что хранится в n?", "8", "5", "3", answer=1),
    "programming-types": choice("Что вернёт Python при вычислении str(27)?", "Число 27", "Строку из двух цифр", "Список цифр", answer=1),
    "programming-conditions": choice("Бесплатная доставка действует при сумме от 900 включительно. Как записать условие?", "total > 900", "total < 900", "total >= 900", answer=2),
    "programming": choice("Сколько раз выполнится тело for i in range(2, 6) в Python?", "4", "5", "6", answer=0),
    "programming-functions": choice("Что получит вызывающий код от функции Python, которая выполнила return 7?", "Текст на экране", "Число 7", "Имя функции", answer=1),
    "programming-lists": choice("В списке names два имени. Как получить второе в Python?", "names[2]", "names[0]", "names[1]", answer=2),
    "control-system": choice("Что служит объектом управления в системе поддержания уровня воды?", "Бак с водой", "Заданная отметка", "Сигнал ошибки", answer=0),
    "control-signals": choice("Уставка равна 12, измерение равно 15. Какова ошибка при e = r − y?", "3", "−3", "27", answer=1),
    "control": choice("Откуда регулятор с обратной связью узнаёт о результате своего воздействия?", "Из расписания", "Только из уставки", "Из измерения выхода", answer=2),
    "control-transfer": choice("Вход U(s) и выход Y(s) известны. Как записать передаточную функцию при нулевых начальных условиях?", "Y(s)/U(s)", "Y(s) + U(s)", "U(s)/Y(s)", answer=0),
    "control-blocks": choice("Два последовательных блока с коэффициентами 2 и 5 работают без обратной связи. Каков общий коэффициент?", "7", "10", "2,5", answer=1),
    "control-transients": choice("Как ведёт себя свободная составляющая exp(−2t) при увеличении времени?", "Растёт", "Постоянна", "Затухает", answer=2),
}


# New versions remain pending until the teacher reviews each question.
TAU_FOLLOWUPS = {
    "control-system": (
        choice("Какое устройство в термостате измеряет температуру комнаты?", "Нагреватель", "Датчик температуры", "Задатчик", answer=1),
        choice("В системе автополива контроллер открывает клапан по сигналу датчика. Что выполняет управляющую команду?", "Датчик", "Заданная влажность", "Клапан", answer=2),
    ),
    "control-signals": (
        choice("Какой сигнал является уставкой в системе поддержания скорости?", "Желаемая скорость", "Измеренная скорость", "Положение педали", answer=0),
        choice("Регулятор вычисляет e = r − y. Что означает положительная ошибка?", "Выход выше уставки", "Выход ниже уставки", "Выход равен уставке", answer=1),
    ),
    "control": (
        choice("Обогреватель включается по таймеру даже в жару. Что замкнёт контур по температуре?", "Более точные часы", "Увеличение мощности", "Коррекция нагрева по измеренной температуре", answer=2),
        choice("Отрицательная обратная связь поддерживает уровень воды. Как изменить приток, если уровень стал выше заданного, а сток постоянен?", "Уменьшить приток", "Увеличить приток", "Повысить уставку", answer=0),
    ),
    "control-transfer": (
        choice("При нулевых начальных условиях Y(s) = 4U(s)/(s + 2). Какова передаточная функция?", "4/(s + 2)", "(s + 2)/4", "4U(s)", answer=0),
        choice("Звено имеет передаточную функцию 3/(s + 1). Какой образ выхода соответствует входу U(s) при нулевых начальных условиях?", "U(s) + 3/(s + 1)", "3U(s)/(s + 1)", "(s + 1)U(s)/3", answer=1),
    ),
    "control-blocks": (
        choice("Два параллельных звена получают один вход, их выходы складываются. Коэффициенты равны 2 и 3. Каков общий коэффициент?", "6", "1", "5", answer=2),
        choice("На сумматор приходят сигнал 7 со знаком плюс и сигнал 2 со знаком минус. Чему равен выход?", "5", "9", "−5", answer=0),
    ),
    "control-transients": (
        choice("После скачка задания выход сначала превысил установившийся уровень, затем вернулся к нему. Как называется это превышение?", "Запаздывание", "Перерегулирование", "Статическая ошибка", answer=1),
        choice("Какое звено быстрее достигнет 90% установившегося значения при t в секундах?", "Оба одновременно", "С откликом 1 − exp(−t)", "С откликом 1 − exp(−4t)", answer=2),
    ),
}
