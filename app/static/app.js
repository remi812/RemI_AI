const list = document.querySelector('#discipline-list');
const message = document.querySelector('#message');
const count = document.querySelector('#count');
const topicsSection = document.querySelector('#topics-section');
const topicsTitle = document.querySelector('#topics-title');
const topicsMessage = document.querySelector('#topics-message');
const topicsList = document.querySelector('#topics-list');
const patterns = ['∑', '∫', '{ }', '◈', '⌁'];
const topicMapView = document.querySelector('#topic-map-view');
const topicPreview = document.querySelector('#topic-preview');
const previewGraph = document.querySelector('#topic-preview-graph');
let previewRequest = 0;
let topicTrigger;
let topicsRequest = 0;
let selectedDiscipline = null;
let disciplineMap;
const stateNames = {mastered:'Достаточно верных ответов', possible_gap:'Вероятный пробел', needs_review:'Требует уточнения'};
const introNames = {passed:'Вводная проверка пройдена', review:'Стоит разобрать', insufficient:'Недостаточно ответов для вывода'};
function mapButton(text, callback) {
  const button = document.createElement('button');
  button.type = 'button'; button.className = 'secondary-button'; button.textContent = text; button.onclick = callback;
  return button;
}
function drawIntroduction(topics, discipline, active = false) {
  const box = document.querySelector('#map-intro');
  box.replaceChildren();
  document.querySelector('#catalog-language').hidden = active || discipline.name !== 'Основы программирования';
  const ordered = topics.filter(t => t.slug && t.slug !== 'modeling').sort((a,b) => {
    const depth = slug => Math.max(0,...disciplineMap.topics[slug].parents.map(parent => 1 + depth(parent)));
    return depth(a.slug) - depth(b.slug);
  });
  box.hidden = !ordered.length;
  if (box.hidden) return;
  const items = ordered.filter(t => disciplineMap.topics[t.slug].orientation);
  const summaries = items.map(t => disciplineMap.topics[t.slug].orientation);
  const total = summaries.reduce((n, s) => n+s.total, 0);
  const done = summaries.reduce((n, s) => n+s.completed, 0);
  const pending = items.filter(t => disciplineMap.topics[t.slug].orientation.next);
  const title = document.createElement('h3');
  title.textContent = 'С чего начать в этой дисциплине';
  const info = document.createElement('p'); box.append(title,info);
  if (!total) { info.textContent = 'Вопросы для вводной проверки ожидают допуска.'; return; }
  const policy = disciplineMap.orientation_policy;
  info.textContent = 'Для вывода по теме нужно ответить минимум на '+policy.minimum+
    ' разных вопроса. Порог прохождения — '+policy.pass_percent+'% верных ответов. Пропуски не учитываются.';
  const signed = disciplineMap.signed_in;
  if (!signed) {
    const login = document.createElement('a'); login.className = 'primary-button'; login.textContent = 'Войти для вводной проверки';
    login.href = '/profile?discipline=' + discipline.discipline_id; box.append(login); return;
  }
  if (!active && pending.length) {
    box.append(mapButton(done ? 'Продолжить вводную проверку · ' + done + ' из ' + total : 'Пройти вводную проверку · вопросов: ' + total,
      () => drawIntroduction(topics,discipline,true)));
  }
  if (active && pending.length) {
    const topic = pending[0], q = disciplineMap.topics[topic.slug].orientation.next;
    title.textContent = topic.name + ' · ' + (done + 1) + ' из ' + total;
    title.tabIndex = -1; title.focus({preventScroll:true}); info.textContent = q.question_text;
    const actions = document.createElement('div'); actions.className = 'intro-answers';
    const error = document.createElement('p'); error.setAttribute('role','alert');
    async function answer(action,value='') {
      for (const b of actions.children) b.disabled = true;
      try {
        const response = await fetch('/api/maps/'+discipline.discipline_id+'/'+topic.slug+'/orientation',{
          method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,value,version:q.question_version_id})});
        const data = await response.json();
        if (!response.ok) throw Error(data.detail || 'Не удалось сохранить ответ.');
        if (selectedDiscipline !== discipline || !box.contains(actions)) return;
        disciplineMap.topics[topic.slug].orientation = data.orientation; drawTopicsMap(topics,discipline); drawIntroduction(topics,discipline,true);
      } catch (e) { error.textContent = e.message; for (const b of actions.children) b.disabled = false; }
    }
    q.options_snapshot.forEach(o => actions.append(mapButton(o,() => answer('answer',o))));
    actions.append(mapButton('Пропустить',() => answer('skipped')));
    box.append(actions,error);
  }
  if (!pending.length) {
    const weak = t => {
      const row = disciplineMap.topics[t.slug], measured = disciplineMap.results[row.goal];
      if (measured) return measured.knowledge_status !== 'mastered';
      return row.orientation?.outcome === 'review';
    };
    const next = ordered.find(weak);
    info.textContent = 'Вводная проверка завершена.';
    const insufficient = ordered.filter(t => !['passed','review'].includes(disciplineMap.topics[t.slug].orientation?.outcome));
    if (insufficient.length) info.textContent += ' Недостаточно ответов для вывода по темам: '+insufficient.map(t => t.name).join(', ')+'.';
    if (next) info.textContent += ' Стоит начать с темы «'+next.name+'».';
    if (next) box.append(mapButton('Открыть тему «'+next.name+'»',() => topicsList.querySelector('[data-slug="'+next.slug+'"]').click()));
  }
}
let demoState = null;
const demoSection = document.querySelector('#demo-section');
const demoForm = document.querySelector('#demo-form');
const demoOptions = document.querySelector('#demo-options');
const checkAnswer = document.querySelector('#check-answer');
const nextQuestion = document.querySelector('#next-question');

function topicWord(number) {
  const last = number % 10;
  const lastTwo = number % 100;
  if (last === 1 && lastTwo !== 11) return 'тема';
  if (last >= 2 && last <= 4 && (lastTwo < 12 || lastTwo > 14)) return 'темы';
  return 'тем';
}

async function getJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error('Ошибка загрузки');
  return response.json();
}

function retryLoad(container, message, load) {
  const retry = document.createElement('button');
  retry.type = 'button';
  retry.className = 'secondary-button';
  retry.textContent = 'Повторить загрузку';
  retry.onclick = load;
  container.replaceChildren(document.createTextNode(message + ' '), retry);
}

async function showTopics(discipline, button) {
  const request = ++topicsRequest;
  selectedDiscipline = discipline;
  disciplineMap = null;
  document.querySelector("#map-intro").hidden = true;
  showProgrammingGuide(document.querySelector("#catalog-language"),discipline.name === "Основы программирования" ? "programming-conditions" : null);
  demoState = null;
  demoSection.hidden = true;
  document.querySelector('#demo-availability').textContent = 'Два фиксированных примера. Ответы не влияют на профиль.';
  document.querySelectorAll('.discipline-card').forEach(card => {
    card.classList.remove('selected');
    card.setAttribute('aria-pressed', 'false');
  });
  button.classList.add('selected');
  button.setAttribute('aria-pressed', 'true');
  topicsSection.hidden = false;
  previewRequest++;
  topicMapView.hidden = false;
  topicPreview.hidden = true;
  topicsTitle.textContent = discipline.name;
  topicsList.replaceChildren();
  const resources = document.querySelector('#resource-list');
  resources.textContent = 'Загружаем материалы…';
  getJson(`/api/disciplines/${discipline.discipline_id}/resources`).then(result => {
    if (request !== topicsRequest) return;
    resources.replaceChildren();
    for (const resource of result.resources) {
      const item = document.createElement('article');
      item.className = 'resource-card';
      const title = document.createElement(resource.link_status === 'unconfirmed' ? 'strong' : 'a');
      title.textContent = resource.title;
      if (resource.link_status !== 'unconfirmed' && /^https:\/\//.test(resource.url)) {
        title.href = resource.url;
        title.target = '_blank';
        title.rel = 'noopener noreferrer';
      }
      const meta = document.createElement('p');
      meta.textContent = `${resource.kind} · ${resource.provider}${resource.link_status === 'unconfirmed' ? ' · ссылка проверяется' : resource.link_status === 'title_only' ? ' · условия доступа уточняются' : ''}`;
      const description = document.createElement('p');
      description.textContent = resource.description || '';
      item.append(title, meta, description);
      resources.append(item);
    }
    if (!result.resources.length) resources.textContent = 'Материалы пока не добавлены.';
  }).catch(() => {
    if (request === topicsRequest) retryLoad(resources,'Не удалось загрузить материалы.',() => showTopics(discipline,button));
  });
  topicsMessage.textContent = 'Загружаем темы…';
  try {
    const [result, summary] = await Promise.all([getJson(`/api/disciplines/${discipline.discipline_id}/topics`),getJson(`/api/maps/${discipline.discipline_id}`)]);
    if (request !== topicsRequest) return;
    topicsMessage.textContent = result.topics.length ? '' : 'Темы для этой дисциплины пока не добавлены.';
    disciplineMap = summary;
    drawTopicsMap(result.topics, discipline);
    drawIntroduction(result.topics, discipline);
    if (document.activeElement === button) topicsList.querySelector('button')?.focus();

  } catch {
    if (request !== topicsRequest) return;
    retryLoad(topicsMessage,'Не удалось загрузить темы.',() => showTopics(discipline,button));
  }
  topicsSection.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function drawTopicsMap(topics, discipline) {
  topicsList.replaceChildren();
  if (!topics.length) return;
  const ids = new Map(topics.map(t => [t.slug,t.topic_id]));
  const parents = topics.flatMap(t => (disciplineMap.topics[t.slug]?.parents || []).filter(p => ids.has(p)).map(p => ({
    prerequisite_id:ids.get(p),competency_id:t.topic_id})));
  const sources = new Set(parents.map(e => e.prerequisite_id));
  const edges = parents.concat(topics.filter(t => !sources.has(t.topic_id)).map(t => ({prerequisite_id:t.topic_id,competency_id:0})));
  const layout = RemiMapLayout.layout([...topics.map(t=>({competency_id:t.topic_id})),{competency_id:0}],edges,0,146,69);
  const {width,height} = layout;
  topicsList.style.minWidth = `${width}px`;
  topicsList.style.height = `${height}px`;
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', `0 0 1000 ${height}`);
  svg.setAttribute('preserveAspectRatio', 'none');
  svg.setAttribute('aria-hidden', 'true');
  const positions = topics.map(t => layout.points.get(t.topic_id));
  for (const edge of layout.edges) {
    const point = layout.points.get(edge.prerequisite_id), target = layout.points.get(edge.competency_id);
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path'), middle = (point.y + target.y)/2;
    path.setAttribute('d', `M ${point.x} ${point.y} C ${point.x} ${middle}, ${target.x} ${middle}, ${target.x} ${target.y}`);
    svg.append(path);
  }
  topicsList.append(svg);
  topics.forEach((topic, index) => {
    const slug = topic.slug;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = `topic-map-node ${slug ? 'available' : 'pending'}`;
    button.style.left = `${positions[index].x / 10}%`;
    button.style.top = `${positions[index].y}px`;
    const title = document.createElement('strong'); title.textContent = topic.name;
    const note = document.createElement('small'); note.textContent = slug === 'modeling' ? 'Обзорная карта' : slug ? 'Открыть карту темы ↗' : 'Маршрут готовится';
    button.dataset.slug = slug;
    button.style.order = String(positions[index].y);
    const row = disciplineMap.topics[slug];
    if (row) {
      const learned = row.skills.filter(id => disciplineMap.results[id]?.knowledge_status === 'mastered').length;
      const gaps = row.skills.filter(id => disciplineMap.results[id]?.knowledge_status === 'possible_gap').length;
      const measured = disciplineMap.results[row.goal];
      const details = [measured && 'Цель: '+stateNames[measured.knowledge_status], learned && 'Навыков с достаточным числом верных ответов: '+learned+' из '+row.skills.length, gaps && 'Навыков для повторения: '+gaps,
        row.orientation?.outcome ? introNames[row.orientation.outcome]+' · верно '+row.orientation.correct+' из '+row.orientation.answered :
          !row.orientation && slug !== 'modeling' ? 'Пока нет допущенных вводных вопросов' : ''].filter(Boolean);
      if (details.length) note.textContent = details.join(' · ');
      button.dataset.state = measured?.knowledge_status || row.orientation?.outcome || '';
      if (row.parents.length) {
        const deps = document.createElement('small'); deps.textContent = 'После: '+row.parents.map(p=>disciplineMap.topics[p].title).join(', ');
        button.append(title,note,deps);
      } else button.append(title,note);
    } else button.append(title,note);
    button.addEventListener('click', () => openTopic(topic, slug, button, discipline));
    topicsList.append(button);
  });
  const root = document.createElement('div'); root.className = 'topic-map-root';
  root.style.top = layout.points.get(0).y+'px'; root.style.left = layout.points.get(0).x/10+'%'; root.style.order = String(layout.points.get(0).y);
  const rootLabel = document.createElement('small'); rootLabel.textContent = 'ДИСЦИПЛИНА';
  const rootName = document.createElement('strong'); rootName.textContent = discipline.name;
  root.append(rootLabel, rootName); topicsList.append(root);
}

async function openTopic(topic, slug, button, discipline) {
  topicTrigger = button;
  const request = ++previewRequest;
  const rect = topicsList.getBoundingClientRect(), target = button.getBoundingClientRect();
  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!topicMapView.hidden && !reduced && topicsList.animate) {
    topicsList.style.transformOrigin = `${target.left + target.width / 2 - rect.left}px ${target.top + target.height / 2 - rect.top}px`;
    const animation = topicsList.animate([{transform:'scale(1)', opacity:1}, {transform:'scale(1.6)', opacity:0}], {duration:380, easing:'ease-in', fill:'forwards'});
    try { await animation.finished; } catch {}
    animation.cancel();
  }
  if (request !== previewRequest || selectedDiscipline !== discipline) return;
  topicMapView.hidden = true;
  topicPreview.hidden = false;
  document.querySelector('#topic-preview-title').textContent = topic.name;
  const message = document.querySelector('#topic-preview-message');
  const testLink = document.querySelector('#topic-test-link');
  const scroll = document.querySelector('#topic-preview-scroll');
  const overview = document.querySelector('#modeling-overview');
  overview.hidden = true;
  showProgrammingGuide(document.querySelector('#preview-language'),slug);
  scroll.hidden = true; testLink.hidden = true;
  previewGraph.replaceChildren();
  if (!slug) {
    message.textContent = 'Карту и тест для этой темы ещё готовим.';
  } else {
    message.textContent = 'Загружаем карту темы…';
    const adaptive = slug !== 'modeling';
    if (adaptive) testLink.href = `/learn/${slug}`;
    testLink.textContent = 'Открыть диагностику и мой прогресс →';
    try {
      const pilot = await getJson(adaptive ? `/api/learn/${slug}/preview` : '/api/overview/modeling');
      if (request !== previewRequest) return;
      const goal = pilot.nodes.find(node => node.name === pilot.goal);
      if (!goal) throw new Error('Цель не найдена');
      renderPreview(pilot, goal, node => openSkillDialog({
        node, slug, available: adaptive && pilot.availability.available,
        result: disciplineMap.results[node.competency_id],
        signedIn: disciplineMap.signed_in,
        personalized: adaptive && disciplineMap.signed_in,
        start: () => { location.href = '/learn/'+slug+'?skill='+node.competency_id; }
      }));
      message.textContent = goal.description + (adaptive && !pilot.availability.available ? ' Диагностика ожидает допуска преподавателя.' : '');
      scroll.hidden = false; testLink.hidden = !adaptive || !pilot.availability.available;
      if (!adaptive) {
        const container = document.querySelector('#modeling-materials');
        container.replaceChildren();
        for (const item of pilot.materials) {
          const card = document.createElement('article'); card.className = 'resource-card';
          const link = document.createElement('a'); link.href = item.url;
          link.textContent = item.course + ' · ' + item.title;
          link.target = '_blank'; link.rel = 'noopener noreferrer';
          const description = document.createElement('p'); description.textContent = item.description;
          card.append(link, description); container.append(card);
        }
        if (!pilot.materials.length) container.textContent = 'Материалы обзора ожидают проверки.';
        overview.hidden = false;
      }
    } catch {
      if (request !== previewRequest) return;
      retryLoad(message,'Не удалось загрузить карту темы.',() => openTopic(topic,slug,button,discipline));
    }
  }
  topicPreview.classList.remove('topic-reveal');
  void topicPreview.offsetWidth;
  topicPreview.classList.add('topic-reveal');
  topicPreview.focus({preventScroll:true});
  topicPreview.scrollIntoView({behavior: reduced ? 'auto' : 'smooth', block:'nearest'});
}

function renderPreview(pilot, goal, selectNode) {
  const layout = RemiMapLayout.layout(pilot.nodes, pilot.edges, goal.competency_id, 132, 55);
  previewGraph.style.height = `${layout.height}px`; previewGraph.style.minWidth = `${layout.width}px`;
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', `0 0 1000 ${layout.height}`); svg.setAttribute('preserveAspectRatio', 'none'); svg.setAttribute('aria-hidden', 'true');
  for (const edge of layout.edges) {
    const a = layout.points.get(edge.prerequisite_id), b = layout.points.get(edge.competency_id), middle = (a.y + b.y) / 2;
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', `M ${a.x} ${a.y} C ${a.x} ${middle}, ${b.x} ${middle}, ${b.x} ${b.y}`); svg.append(path);
  }
  previewGraph.replaceChildren(svg);
  for (const node of layout.nodes) {
    const button = document.createElement('button'); button.type = 'button';
    const isGoal = node.competency_id === goal.competency_id;
    button.className = `preview-node${isGoal ? ' preview-goal' : ''}`;
    const coords = layout.points.get(node.competency_id); button.style.left = `${coords.x / 10}%`; button.style.top = `${coords.y}px`;
    button.textContent = node.name;
    const result = disciplineMap?.results[node.competency_id];
    if (result) {
      const badge = document.createElement('small'); badge.className = 'skill-evidence';
      badge.textContent = stateNames[result.knowledge_status]+' · '+result.correct+' из '+result.total+' · '+result.source;
      button.dataset.state = result.knowledge_status; button.append(badge);
    }
    if (isGoal) button.setAttribute('aria-label', button.textContent+' — текущая цель');
    button.onclick = () => selectNode(node);
    previewGraph.append(button);
  }
}

document.querySelector('#topic-back').addEventListener('click', () => {
  previewRequest++; topicPreview.hidden = true; topicMapView.hidden = false; topicTrigger?.focus();
});

function renderDiscipline(discipline, index) {
  const card = document.createElement('button');
  card.className = `discipline-card color-${index % patterns.length}`;
  card.type = 'button';
  card.setAttribute('aria-pressed', 'false');

  const top = document.createElement('span');
  top.className = 'card-top';
  const symbol = document.createElement('span');
  symbol.className = 'card-symbol';
  symbol.textContent = patterns[index % patterns.length];
  symbol.setAttribute('aria-hidden', 'true');
  const arrow = document.createElement('span');
  arrow.className = 'card-arrow';
  arrow.textContent = '↗';
  arrow.setAttribute('aria-hidden', 'true');
  top.append(symbol, arrow);

  const title = document.createElement('span');
  title.className = 'card-title';
  title.textContent = discipline.name;
  const description = document.createElement('span');
  description.className = 'card-description';
  description.textContent = discipline.description || 'Изучи основные темы и понятия.';
  const bottom = document.createElement('span');
  bottom.className = 'card-bottom';
  bottom.textContent = `${discipline.topic_count} ${topicWord(discipline.topic_count)}`;

  card.append(top, title, description, bottom);
  card.addEventListener('click', () => showTopics(discipline, card));
  return card;
}

async function loadDisciplines() {
  try {
    const result = await getJson('/api/disciplines');
    list.replaceChildren(...result.disciplines.map(renderDiscipline));
    const requested = new URLSearchParams(location.search).get('discipline');
    const index = result.disciplines.findIndex(d => String(d.discipline_id) === requested);
    if (index >= 0) list.children[index].click();
    message.textContent = result.disciplines.length ? '' : 'Дисциплины пока не добавлены.';
    message.hidden = result.disciplines.length > 0;
    count.textContent = `${result.disciplines.length} В КАТАЛОГЕ`;
  } catch {
    message.textContent = 'Не удалось загрузить дисциплины. Обнови страницу или попробуй позже.';
    const retry = document.createElement('button'); retry.textContent = 'Повторить загрузку'; retry.className = 'secondary-button'; retry.onclick = loadDisciplines; message.append(' ',retry);
    message.classList.add('error');
    count.textContent = 'НЕТ СОЕДИНЕНИЯ';
  }
}

document.querySelector('#close-topics').addEventListener('click', () => {
  topicsRequest++;
  previewRequest++;
  document.querySelector('.discipline-card.selected')?.focus();
  selectedDiscipline = null;
  demoState = null;
  demoSection.hidden = true;
  topicsSection.hidden = true;
  document.querySelectorAll('.discipline-card').forEach(card => {
    card.classList.remove('selected');
    card.setAttribute('aria-pressed', 'false');
  });
});

function renderDemo() {
  const finished = document.querySelector('#demo-finished');
  const progress = document.querySelector('#demo-progress');
  demoForm.hidden = demoState.finished;
  finished.hidden = !demoState.finished;
  if (demoState.finished) {
    progress.textContent = '';
    return;
  }
  const question = demoState.questions[demoState.index];
  progress.textContent = `ВОПРОС ${demoState.index + 1} ИЗ ${demoState.questions.length}`;
  document.querySelector('#demo-question').textContent = question.question;
  demoOptions.replaceChildren();
  for (const [index, text] of question.options.entries()) {
    const label = document.createElement('label');
    label.className = 'demo-option';
    const input = document.createElement('input');
    input.type = 'radio';
    input.name = 'demo-answer';
    input.value = String(index);
    input.disabled = demoState.checked;
    input.checked = demoState.chosen === index;
    input.addEventListener('change', () => { checkAnswer.disabled = false; });
    const caption = document.createElement('span');
    caption.textContent = text;
    label.append(input, caption);
    demoOptions.append(label);
  }
  const feedback = document.querySelector('#demo-feedback');
  feedback.hidden = !demoState.checked;
  if (demoState.checked) {
    const isCorrect = demoState.chosen === question.answer;
    feedback.textContent = isCorrect ? 'Верно.' : 'Неверно.';
    feedback.classList.toggle('incorrect', !isCorrect);
  }
  checkAnswer.hidden = demoState.checked;
  checkAnswer.disabled = true;
  nextQuestion.hidden = !demoState.checked;
  nextQuestion.textContent = demoState.index + 1 === demoState.questions.length ? 'Завершить пример' : 'Следующий вопрос →';
}

async function startDemo() {
  const discipline = selectedDiscipline;
  if (!globalThis.RemiDemoQuestions) {
    try { await import('/static/demo-data.js'); }
    catch { document.querySelector('#demo-availability').textContent = 'Пример не загрузился. Попробуйте ещё раз.'; return; }
  }
  if (selectedDiscipline !== discipline) return;
  const questions = selectedDiscipline && RemiDemoQuestions[selectedDiscipline.name];
  if (!questions) return;
  demoState = RemiDemoEngine.start(questions);
  document.querySelector('#demo-discipline').textContent = selectedDiscipline.name;
  demoSection.hidden = false;
  renderDemo();
  demoSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
  demoSection.focus({ preventScroll: true });
}

document.querySelector('#start-demo').addEventListener('click', startDemo);
document.querySelector('#restart-demo').addEventListener('click', startDemo);
document.querySelector('#close-demo').addEventListener('click', () => {
  demoSection.hidden = true;
  demoState = null;
  document.querySelector('#start-demo').focus();
});
demoForm.addEventListener('submit', event => {
  event.preventDefault();
  const chosen = demoForm.querySelector('input[name="demo-answer"]:checked');
  if (!chosen || !demoState || demoState.checked) return;
  demoState = RemiDemoEngine.answer(demoState, Number(chosen.value));
  renderDemo();
  document.querySelector('#demo-feedback').focus();
});
nextQuestion.addEventListener('click', () => {
  if (!demoState || !demoState.checked) return;
  demoState = RemiDemoEngine.next(demoState);
  renderDemo();
  if (demoState.finished) document.querySelector('#restart-demo').focus();
  else document.querySelector('#demo-question').focus();
});

loadDisciplines();
