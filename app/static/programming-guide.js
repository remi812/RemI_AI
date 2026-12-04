(() => {
  const examples = {
    'programming-variables': ['Сохраняем число в переменной.', 'points = 12', 'let points = 12;', 'int points = 12;'],
    'programming-types': ['Преобразуем строку «12» в целое число.', 'n = int("12")', 'const n = Number("12");', 'int n = std::stoi("12");'],
    'programming-conditions': ['Выбираем подпись для термометра в зависимости от температуры.', 'label = \"мороз\" if temp < 0 else \"тепло\"', 'const label = temp < 0 ? "мороз" : "тепло";', 'std::string label = temp < 0 ? "мороз" : "тепло";'],
    'programming': ['Выводим названия цветов по очереди.', 'for color in ["синий", "белый"]:\n    print(color)', 'for (const color of ["синий", "белый"]) console.log(color);', 'for (auto color : {"синий", "белый"}) std::cout << color;'],
    'programming-functions': ['Функция получает число и возвращает его квадрат.', 'def square(x):\n    return x * x', 'function square(x) {\n  return x * x;\n}', 'int square(int x) {\n  return x * x;\n}'],
    'programming-lists': ['Добавляем 7 в конец коллекции.', 'values = [2, 4]\nvalues.append(7)', 'const values = [2, 4];\nvalues.push(7);', 'std::vector<int> values{2, 4};\nvalues.push_back(7);'],
  };
  window.showProgrammingGuide = (container, slug) => {
    container.replaceChildren();
    container.hidden = !examples[slug];
    if (container.hidden) return;
    const names = ['Python', 'JavaScript', 'C++'];
    const title = document.createElement('h3');
    title.textContent = 'Программирование на примере';
    const intro = document.createElement('p');
    intro.textContent = 'Основной язык курса — Python: короткие записи позволяют сосредоточиться на алгоритме. Диагностика и материалы используют Python. Для сравнения можно переключить язык примера.';
    const label = document.createElement('label');
    label.textContent = 'Язык примера ';
    const select = document.createElement('select');
    names.forEach(name => select.add(new Option(name,name)));
    try { select.value = localStorage.getItem('remi-explanation-language') || 'Python'; } catch {}
    if (!names.includes(select.value)) select.value = 'Python';
    label.append(select);
    const desc = document.createElement('p'), code = document.createElement('pre');
    desc.textContent = examples[slug][0];
    const render = () => { code.textContent = examples[slug][1 + names.indexOf(select.value)]; };
    select.onchange = () => {
      try { localStorage.setItem('remi-explanation-language',select.value); } catch {}
      render();
    };
    render();
    container.append(title,intro,label,desc,code);
  };
})();
