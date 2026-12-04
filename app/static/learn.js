'use strict';
const $ = id => document.getElementById(id);
const slug = location.pathname.startsWith('/learn/') ? location.pathname.split('/').pop()
  : new URLSearchParams(location.search).get('pilot') || 'derivatives';
const api = '/api/learn/' + encodeURIComponent(slug);
const reasons = {sufficient:'Собрано достаточно ответов', exhausted:'Вы уже видели все доступные задания или для этого навыка ещё нет проверенных вопросов.',
  limit:'Достигнут лимит проверки', student:'Проверка завершена студентом'};
const labels = {mastered:'Достаточно верных ответов',possible_gap:'Вероятный пробел',needs_review:'Требует уточнения',not_assessed:'Не проверено'};
let pilot, account, progress, current, reviews = [], visibleReviews = [];
function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}
async function request(url, body) {
  const response = await fetch(url, body === undefined ? {cache:'no-store'} :
    {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const error = new Error(typeof data.detail === 'string' ? data.detail : 'Проверьте введённые данные.');
    error.status = response.status;
    throw error;
  }
  return response.json();
}
function action(fn) {
  return async event => {
    event?.preventDefault();
    const target = event?.submitter || event?.currentTarget;
    if (target) target.disabled = true;
    $('error').textContent = '';
    try { await fn(event); }
    catch (error) { $('error').textContent = error.message; $('error').focus(); }
    finally { if (target) target.disabled = false; }
  };
}
const nodeById = id => pilot.nodes.find(n => n.competency_id === id);
const goal = () => pilot.nodes.find(n => n.name === pilot.goal);
function notice(text) { $('notice').textContent = text; $('notice').hidden = !text; }
function map(node) {
  const states = {};
  for (const n of pilot.nodes) {
    const result = progress?.results[n.competency_id];
    if (result) states[n.name] = {...result,status:result.knowledge_status};
  }
  drawSkillMap($('graph'),pilot,node,states,openNode);
}
function topicLink(link, node) {
  const target = node?.related_route;
  link.hidden = !target;
  if (target) {
    link.href = '/learn/'+target.slug+'?from='+encodeURIComponent(slug);
    link.textContent = 'Разобрать в теме «'+target.topic+'» · '+target.discipline+' →';
  }
}
function openNode(node) {
  const available = progress?.availability || pilot.availability;
  const active = progress?.history.find(s => s.status === 'in_progress');
  const remaining = available.remaining[node.competency_id].retake;
  openSkillDialog({
    slug, node, personalized: !!account, result: progress?.results[node.competency_id],
    available: available.available && (remaining > 0 || active?.retake_skill === node.competency_id)
      && (!active || active.retake_skill === node.competency_id),
    unavailable: active && active.retake_skill !== node.competency_id ? 'Сначала завершите текущую проверку.' :
      available.available && !remaining ? 'Вы уже видели все задания по этому навыку.' : undefined,
    start: async () => {
      if (account) await begin(node.competency_id);
      else {
        const url = new URL(location.href);
        url.searchParams.set('skill',node.competency_id);
        history.replaceState(null,'',url);
        $('credentials').elements.email.focus();
      }
    }
  });
}
function renderMaterials(data, container, mode, limit = data.items.length) {
  mode.textContent = {semantic:'Подобрано по смыслу цели и навыка · MiniLM', links:'Подобрано по теме навыка. Смысловой поиск сейчас недоступен.',
    empty:'Подходящего одобренного материала для этого навыка пока нет.'}[data.mode];
  if (data.items.length === 1 && data.mode === 'semantic') mode.textContent = 'Единственный допущенный раздел по этому навыку.';
  container.replaceChildren();
  for (const item of data.items.slice(0, limit)) {
    const card = element('article',''); card.className = 'resource-card';
    const link = element('a',item.title); link.href = item.url; link.target = '_blank'; link.rel = 'noopener noreferrer';
    card.append(element('strong',item.course),link,element('p',item.access),element('p',item.reason)); container.append(card);
  }
}
function overview() {
  $('next-box').hidden = !progress?.history.some(s => s.status !== 'in_progress');
  map(goal());
}
$('next-skill').onclick = action(() => openNode(nodeById(progress.next)));
function showRetakeChange(history) {
  const finished = history.filter(s => s.status !== 'in_progress');
  const last = finished[0];
  $('change-box').hidden = !last?.retake_skill;
  if (!last?.retake_skill) return;
  const attempt = last.estimates.find(e => e.competency_id === last.retake_skill);
  const effective = progress.results[last.retake_skill];
  const partial = attempt?.knowledge_status === 'needs_review' || !attempt?.total;
  $('change-skill').textContent = nodeById(last.retake_skill).name;
  const score = e => e.correct+' из '+e.total;
  const outcome = attempt?.total ? score(attempt) : 'ответов нет';
  const assessment = effective?.total ? labels[effective.knowledge_status]+' ('+score(effective)+')' : 'Не проверено';
  $('change-result').textContent = (partial ? 'Частичная попытка' : 'Попытка')+' · '+outcome+'. Действующая оценка · '+assessment+'.';
}
async function showStudySteps(state) {
  const [first] = state.steps;
  $('step-heading').textContent = first ? 'Следующий шаг' : 'Проверка завершена';
  $('next-text').textContent = first ? nodeById(first.skill).name : (slug === 'programming-conditions' ?
    'Проверили, как вы предсказываете результат простого условного выражения Python.' :
    'Результаты относятся к заданиям по навыкам, отмеченным на карте.') +
    ' Навыков без ответов: '+pilot.nodes.filter(n => !state.results[n.competency_id]?.total).length+'.';
  $('next-skill').hidden = !first;
  topicLink($('next-route'),first && nodeById(first.skill));
  $('step-path').hidden = !first || first.path.length < 2;
  $('step-path').textContent = first?.path.length > 1 ? 'Путь к цели: ' + first.path.map(id => nodeById(id).name).join(' → ') : '';
  $('step-mode').textContent = '';
  $('step-resources').replaceChildren();
  if (!first) return;
  $('step-mode').textContent = 'Подбираем раздел курса…';
  try {
    const data = await request(api+'/skills/'+first.skill+'/materials');
    if (progress === state) renderMaterials(data, $('step-resources'), $('step-mode'), 1);
  } catch (error) {
    if (progress === state) $('step-mode').textContent = 'Не удалось загрузить рекомендацию. Откройте подтему, чтобы попробовать ещё раз.';
  }
}
async function refresh() {
  progress = await request(api+'/progress');
  const history = progress.history;
  $('history-box').hidden = !history.length;
  $('history').replaceChildren();
  history.forEach(s => {
    const detail = element('details','');
    detail.append(element('summary',new Date(s.started_at).toLocaleString('ru-RU')+' · '+(s.skill || 'Начальная диагностика')+' · '+(reasons[s.stop_reason] || 'В процессе')));
    for (const e of s.estimates) detail.append(element('p',nodeById(e.competency_id).name+' · '+labels[e.knowledge_status]+' · '+e.correct+' из '+e.total));
    $('history').append(detail);
  });
  const completed = history.some(s => s.status !== 'in_progress');
  $('map-title').textContent = completed ? 'Твоя карта' : 'Предварительная карта';
  showRetakeChange(history);
  const active = history.find(s => s.status === 'in_progress');
  $('start').textContent = active ? 'Продолжить проверку' : completed ? 'Пройти новую диагностику' : 'Начать диагностику';
  const available = progress.availability;
  $('start').hidden = !active && (!available.available || !available.initial_remaining);
  if (!active && !available.available) notice('Доступен обзор карты. Диагностика ожидает допуска преподавателя.');
  else if (!active && !available.initial_remaining) notice('Вы уже видели все вступительные задания для этой цели.');
  overview();
  if (completed) await showStudySteps(progress);
}
function displayQuestion() {
  $('feedback').textContent = ''; $('continue').hidden = true; $('answer-form').hidden = false;
  const q = current.question;
  $('prompt').textContent = q.question_text; $('prompt').focus(); $('answers').replaceChildren();
  if (q.answer_type === 'choice') {
    for (const option of q.options_snapshot) {
      const label = element('label',''), input = document.createElement('input');
      input.type = 'radio'; input.name = 'value'; input.value = option; input.required = true;
      label.append(input,document.createTextNode(option)); $('answers').append(label);
    }
  } else {
    const input = document.createElement('input'); input.name = 'value'; input.required = true; input.maxLength = 256;
    input.setAttribute('aria-label',q.answer_type === 'numeric' ? 'Числовой ответ' : 'Короткий ответ');
    if (q.answer_type === 'numeric') input.inputMode = 'decimal';
    $('answers').append(input, element('small', q.answer_type === 'numeric' ? 'Введите целое число или десятичную дробь, например 0,5.' : 'Введите короткий ответ словами.'));
  }
}
async function continueSession() {
  if (current.done) {
    notice(reasons[current.reason]); current = null; $('quiz').hidden = true;
    $('map-section').hidden = $('actions').hidden = false;
    await refresh(); $('map-title').focus();
  } else { displayQuestion(); }
}
async function begin(skill) {
  current = await request(api+'/start',{skill});
  notice(''); $('quiz').hidden = false; $('actions').hidden = $('map-section').hidden = $('history-box').hidden = true;
  $('quiz-title').textContent = skill ? 'Проверка по теме «'+nodeById(skill).name+'»' : 'Начальная диагностика';
  $('stop').hidden = false;
  await continueSession();
}
$('start').onclick = action(() => begin(progress.history.find(s => s.status === 'in_progress')?.retake_skill || null));
$('stop').onclick = action(async () => {current = await request('/api/learn/sessions/'+current.session_id+'/stop',{}); await continueSession();});
$('continue').onclick = action(continueSession);
$('answer-form').onsubmit = action(async () => {
  const value = new FormData($('answer-form')).get('value');
  try {
    const result = await request('/api/learn/sessions/'+current.session_id+'/answer',{version:current.question.question_version_id,value});
    current = result; $('feedback').textContent = result.correct ? 'Верно' : 'Неверно';
    $('answer-form').hidden = true; $('feedback').focus(); $('continue').hidden = false; $('stop').hidden = result.done;
    $('continue').textContent = result.done ? 'Открыть карту →' : 'Следующий вопрос →';
  } catch (error) {
    if (error.status === 409) { await refresh(); await begin(progress.history.find(s => s.status==='in_progress')?.retake_skill || null); }
    throw error;
  }
});
$('credentials').onsubmit = action(async event => {
  const data = Object.fromEntries(new FormData($('credentials')));
  if (event.submitter.value === 'register' && !data.alias.trim()) throw new Error('Введите псевдоним для регистрации.');
  await request('/api/account/'+event.submitter.value,data); $('credentials').reset(); await loadAccount();
});
$('logout').onclick = action(async () => {await request('/api/account/logout',{}); location.reload();});
async function loadAccount() {
  try { account = await request('/api/account/me'); }
  catch (error) { if (error.status !== 401) throw error; $('auth').hidden = !pilot.availability.available; overview(); return; }
  $('identity').textContent = account.alias; $('identity').title = account.alias; $('logout').hidden = false;
  $('auth').hidden = true; $('moderate').hidden = !account.moderator;
  await refresh();
  $('actions').hidden = false;
  const url = new URL(location.href);
  const target = nodeById(Number(url.searchParams.get('skill')));
  if (target) {
    url.searchParams.delete('skill');
    history.replaceState(null,'',url);
    await begin(target.competency_id);
  } else if (new URLSearchParams(location.search).get('resume') === '1') {
    const active = progress.history.find(s => s.status === 'in_progress');
    if (active) await begin(active.retake_skill);
    else if (progress.next) await openNode(nodeById(progress.next));
    else $('map-title').focus();
  }
}
function showReview() {
  const row = visibleReviews[$('review-list').selectedIndex];
  const detail = $('review-detail'); detail.replaceChildren(); if (!row) return;
  if (row.kind === 'questions') {
    detail.append(element('p',row.skill+' · '+({initial:'Вступительный',retake:'Повторный',orientation:'Вводный по дисциплине'}[row.pilot_phase])+' · версия '+row.version_number),
      element('p',row.title),element('p',(row.options_snapshot||[]).join(' / ')),element('p','Ключ: '+row.expected_answer),element('p',row.evaluation_rules));
  } else {
    const a = element('a',row.title); a.href = row.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
    detail.append(element('p',row.course),a,element('p',row.description),element('p',row.skills.join(' · ')),
      element('p',row.language+' · '+row.access_type+' · проверка ссылки '+row.link_checked_at.slice(0,10)));
  }
}
function filterReviews(selected) {
  const phase = $('review-phase').value, status = $('review-status').value;
  const query = $('review-search').value.trim().toLocaleLowerCase('ru');
  const scope = $('review-scope').value;
  const skills = new Set(pilot.nodes.map(n => n.name));
  visibleReviews = reviews.filter(item => {
    const names = item.skills || [item.skill];
    return (scope === 'all' || names.some(name => skills.has(name))) &&
      (!phase || phase === (item.pilot_phase || item.kind)) && (!status || status === item.status) &&
      [item.title,item.course,...names].filter(Boolean).join(' ').toLocaleLowerCase('ru').includes(query);
  });
  $('review-count').textContent = 'Найдено: '+visibleReviews.length+' из '+reviews.length+'.';
  $('decisions').hidden = !visibleReviews.length;
  $('review-list').replaceChildren(...visibleReviews.map(item => element('option',
    ({pending:'Ожидает решения',approved:'Допущено',rejected:'Отклонено'}[item.status])+' · '+item.title)));
  const index = visibleReviews.findIndex(r => r.kind === selected?.kind && r.id === selected.id);
  $('review-list').selectedIndex = visibleReviews.length ? Math.max(index,0) : -1;
  $('review-note').value = ''; showReview();
}
for (const id of ['review-search','review-scope','review-status','review-phase']) {
  $(id).addEventListener('input', () => filterReviews());
}
async function loadReviews(selected) {
  const [data, last] = await Promise.all([request('/api/review'), request('/api/review/graph/'+encodeURIComponent(slug)+'/latest')]);
  reviews = Object.entries(data).flatMap(([kind,items]) => items.map(item => ({...item,kind})));
  $('graph-latest').textContent = last ? 'Последнее решение · '+(last.approved ? 'допуск' : 'отзыв')+
    (last.fingerprint !== pilot.availability.fingerprint ? ' (предыдущая версия карты)' : '')+
    (last.note ? ' · '+last.note : '') : 'Решение по карте ожидается.';
  filterReviews(selected);
}
$('moderate').onclick = action(async () => { $('review').hidden = !$('review').hidden; if (!$('review').hidden) await loadReviews(); });
$('review-list').onchange = () => { $('review-note').value = ''; showReview(); };
for (const [decision,title] of Object.entries({approved:'Допустить',needs_review:'На уточнение',rejected:'Отклонить'})) {
  const button = element('button',title); button.className = 'secondary-button';
  button.onclick = action(async () => {
    const item = visibleReviews[$('review-list').selectedIndex];
    if (!item) return;
    await request('/api/review/'+item.kind+'/'+item.id,{decision,note:$('review-note').value});
    $('review-note').value = ''; await loadReviews(item);
  });
  $('decisions').append(button);
}
for (const [approved,label] of [[true,'Допустить карту'],[false,'Отозвать допуск карты']]) {
  const button = element('button',label);
  button.className = 'secondary-button';
  button.onclick = action(async () => {
    await request('/api/review/graph/'+encodeURIComponent(slug)+'/decision',{fingerprint:pilot.availability.fingerprint,approved,note:$('graph-note').value});
    location.reload();
  });
  $('graph-decisions').append(button);
}
$('retry-page').onclick = () => location.reload();
action(async () => {
  $('retry-page').hidden = false;
  pilot = await request(api+'/preview'); $('title').textContent = pilot.goal; document.title = pilot.topic+' · RemI AI';
  $('synthetic').hidden = !pilot.synthetic;
  const from = new URLSearchParams(location.search).get('from');
  if (from && /^[a-z-]+$/.test(from) && from !== slug) {
    const link = $('origin-map'); link.href = '/learn/'+from; link.textContent = '← Вернуться к исходному маршруту'; link.hidden = false;
  }
  $('map-section').hidden = false;
  if (!pilot.availability.available) notice('Доступен обзор карты. Диагностика ожидает допуска преподавателя.');
  await loadAccount();
  $('retry-page').hidden = true;
})();

