(() => {
  const tips = [
    ['Нарисуй бак с водой и датчик уровня. По какой стрелке регулятор узнает, что воды стало меньше?', 'Обратная связь', 'control'],
    ['Выпиши числа из range(2, 8, 2). Сколько раз сработает цикл? Проверь догадку на примере.', 'Циклы', 'programming'],
    ['Подставь в знаменатель ноль. Какое значение аргумента придётся исключить?', 'Функции', 'functions'],
    ['Набросай график пути по времени. Найди участок, где движение было быстрее всего.', 'Применение производных', 'rates'],
    ['Придумай условие скидки «от 500 рублей». Проверь на бумаге две покупки — за 499 и за 500.', 'Условия', 'programming-conditions'],
    ['Реши уравнение с дробью и подставь ответ обратно. Совпали ли левая и правая части?', 'Алгебра', 'algebra'],
  ];
  const key = 'remi.home.tip';
  let index;

  function showTip() {
    try {
      const previous = localStorage.getItem(key);
      if (previous !== null && tips[Number(previous)]) index = Number(previous);
    } catch { /* Storage may be disabled in this browser. */ }
    index = index === undefined ? Math.floor(Math.random() * tips.length) : (index + 1) % tips.length;
    try { localStorage.setItem(key, String(index)); } catch {}
    const [text, topic, slug] = tips[index];
    document.getElementById('home-tip').textContent = text;
    const link = document.getElementById('tip-link');
    link.href = '/learn/' + slug;
    link.firstElementChild.textContent = 'Открыть тему «' + topic + '»';
  }

  showTip();
  window.addEventListener('pageshow', event => { if (event.persisted) showTip(); });
})();
