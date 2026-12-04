'use strict';
const get = id => document.getElementById(id);
async function api(path, body) {
  const response = await fetch(path.startsWith('/api/') ? path : '/api/account/'+path, body === undefined ? {cache:'no-store'} :
    {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const result = await response.json().catch(() => null);
  if (!response.ok || result === null) throw Object.assign(new Error(typeof result?.detail === 'string' ? result.detail : 'Сервис временно недоступен. Попробуйте ещё раз.'),{status:response.status});
  return result;
}
function say(text) { get('status').textContent = text; get('status').focus(); }
function handle(callback) {
  return async event => {
    event?.preventDefault();
    const control = event?.submitter || event?.currentTarget;
    if (control) control.disabled = true;
    try { await callback(); }
    catch (error) { say(error.message); get('retry').hidden = false; }
    finally { if (control) control.disabled = false; }
  };
}
async function loadSupport() {
  const info = await api('support');
  get('data-notice').textContent = info.data_notice || '';
  get('data-notice').hidden = !info.data_notice;
  get('support').textContent = 'По вопросам доступа и удаления профиля обратитесь к организатору вашей учебной группы.';
  if (info.email) {
    const link = document.createElement('a');
    link.href = 'mailto:'+info.email; link.textContent = info.email;
    get('support').replaceChildren('Вопросы о доступе и удалении данных: ',link);
  }
}
async function load() {
  get('retry').hidden = true;
  let account;
  try { account = await api('me'); }
  catch (error) { if (error.status !== 401) throw error; get('login').hidden = false; return; }
  get('login').hidden = true;
  const [routes, orientation] = await Promise.all([api('routes'),api('orientation')]);
  const next = routes.find(route => route.active) || routes[0];
  const resume = get('resume-route');
  resume.hidden = !next;
  if (next) {
    resume.href = '/learn/'+encodeURIComponent(next.slug)+'?resume=1';
    resume.textContent = (next.active ? 'Продолжить проверку' : 'Посмотреть результат')+' · '+next.title;
    if (!next.active) {
      api('/api/learn/'+encodeURIComponent(next.slug)+'/progress').then(state => {
        if (state.next) resume.textContent = 'Разобрать навык · '+state.steps[0].name;
      }).catch(() => {});
    }
  } else if (orientation.length) {
    resume.hidden = false; resume.textContent = 'Вернуться к вводной проверке · '+orientation[0].name;
    resume.href = '/?discipline='+orientation[0].discipline_id;
  }
  get('routes').replaceChildren(...routes.map(route => {
    const li = document.createElement('li'), link = document.createElement('a');
    link.href = '/learn/'+encodeURIComponent(route.slug); link.className = 'profile-route';
    const group = document.createElement('small'), name = document.createElement('strong'), date = document.createElement('span');
    group.textContent = route.discipline; name.textContent = route.title;
    date.textContent = 'Открыть карту → · '+new Date(route.last_seen).toLocaleDateString('ru-RU');
    link.append(group,name,date); li.append(link); return li;
  }));
  for (const d of orientation) {
    const li = document.createElement('li'), card = document.createElement('a');
    card.className = 'profile-route'; card.href = '/?discipline='+d.discipline_id;
    const label = document.createElement('small'), name = document.createElement('strong'), note = document.createElement('span');
    label.textContent = 'Вводная проверка'; name.textContent = d.name;
    note.textContent = 'Отмечено тем: '+d.topics+' · К карте →';
    card.append(label,name,note); li.append(card); get('routes').append(li);
  }
  get('empty').hidden = routes.length + orientation.length > 0; get('alias').textContent = account.alias;
  get('monogram').textContent = Array.from(account.alias)[0].toUpperCase();
  get('profile-caption').textContent = 'Ваши маршруты и история занятий';
  get('activity-count').textContent = 'Подробных маршрутов: '+routes.length+' · Диагностик: '+routes.reduce((n,r) => n+r.sessions,0);
  get('current-email').textContent = account.email;
  const teacherEntry = get('teacher-entry');
  teacherEntry.replaceChildren();
  if (account.moderator) {
    const link = document.createElement('a');
    link.href = '/moderator/courses';
    link.textContent = 'Кабинет преподавателя';
    teacherEntry.append(link);
  }
  get('settings').hidden = false;
  get('dashboard').hidden = false;
}
for (const [id,path] of [['credentials','login'],['register','register'],['request-code','recovery'],['reset','recovery/finish'],
  ['change-password','password'],['change-email','email'],['confirm-email','email/confirm']]) {
  get(id).onsubmit = handle(async () => {
    const result = await api(path,Object.fromEntries(new FormData(get(id))));
    if (path === 'email/confirm') get('current-email').textContent = result.email;
    get(id).reset(); say(result.message || 'Вы вошли в профиль.');
    if (path === 'login' || path === 'register') {
      const discipline = new URLSearchParams(location.search).get('discipline');
      if (discipline && /^\d+$/.test(discipline)) location.assign('/?discipline='+discipline);
      else await load();
    }
  });
}
get('logout').onclick = handle(async () => {await api('logout',{}); location.reload();});
get('retry').onclick = handle(load);
function trySupport() {
  loadSupport().catch(() => {
    const retry = document.createElement('button');
    retry.className = 'secondary-button'; retry.textContent = 'Повторить запрос';
    retry.onclick = trySupport;
    get('support').replaceChildren('Не удалось загрузить контакт поддержки. ',retry);
  });
}
trySupport();
handle(load)();
