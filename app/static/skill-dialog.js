'use strict';

function openSkillDialog({slug, node, personalized, signedIn = personalized, result, available, unavailable, start}) {
  const dialog = document.createElement('dialog');
  dialog.className = 'skill-dialog';
  dialog.setAttribute('aria-labelledby', 'skill-title');
  dialog.innerHTML = `<button id="back" class="secondary-button" type="button" autofocus>Закрыть</button>
    <h3 id="skill-title"></h3><p class="skill-description"></p><p class="skill-result"></p>
    <h4>Курсы и разделы</h4><p id="mode" role="status">Загружаем материалы…</p>
    <div id="materials" class="resource-list"></div>
    <button id="retake" class="primary-button" type="button">Проверить, понял ли я тему</button>
    <p class="skill-notice" role="status"></p>`;
  const find = selector => dialog.querySelector(selector);
  find('#skill-title').textContent = node.name;
  find('.skill-description').textContent = node.description;
  if (result?.total) find('.skill-result').textContent = 'Верных ответов: '+result.correct+' из '+result.total+'.';
  if (signedIn) {
    const section = document.createElement('details');
    section.innerHTML = `<summary>Предложить курс к этой теме</summary><form>
      <label>Название курса <input name="title" maxlength="200" required></label>
      <label>Ссылка на курс <input name="url" type="url" maxlength="2048" placeholder="https://" required></label>
      <button class="secondary-button">Отправить на модерацию</button></form>
      <p role="status"></p>`;
    find('#materials').after(section);
    const form = section.querySelector('form'), status = section.querySelector('[role=status]');
    form.onsubmit = async event => {
      event.preventDefault();
      const button = form.querySelector('button');
      button.disabled = true;
      try {
        const body = {...Object.fromEntries(new FormData(form)), competency_id:node.competency_id};
        const response = await fetch('/api/course-suggestions',{method:'POST',
          headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        if (!response.ok) throw Error(response.status === 401 ? 'Войдите в профиль.' :
          response.status === 422 ? 'Проверьте название и ссылку на курс.' : 'Не удалось отправить курс.');
        form.reset();
        status.textContent = 'Курс на модерации.';
      } catch (error) { status.textContent = error.message; }
      finally { button.disabled = false; }
    };
  }
  const close = () => dialog.close();
  find('#back').onclick = close;
  dialog.addEventListener('close', () => dialog.remove(), {once:true});
  const check = find('#retake'), notice = find('.skill-notice');
  check.disabled = !available;
  if (!available) notice.textContent = unavailable || 'Диагностика ожидает допуска преподавателя.';
  check.onclick = async () => {
    check.disabled = true;
    try { close(); await start(); }
    catch (error) {
      const message = document.querySelector('#error');
      if (message) { message.textContent = error.message; message.focus(); }
    }
  };
  document.body.append(dialog);
  dialog.showModal();
  const mode = find('#mode'), list = find('#materials');
  async function load() {
    list.replaceChildren();
    mode.textContent = 'Загружаем материалы…';
    try {
      const path = '/api/learn/'+encodeURIComponent(slug)+'/skills/'+node.competency_id;
      const response = await fetch(path+(personalized ? '/materials' : '/courses'), {cache:'no-store'});
      if (!response.ok) throw Error();
      const data = await response.json();
      if (!dialog.open) return;
      mode.textContent = !data.items.length ? 'Курсов по теме пока нет' :
        data.mode === 'semantic' ? 'Подобрано по смыслу цели и навыка · MiniLM' : 'Подобрано по теме навыка.';
      for (const item of data.items) {
        const card = document.createElement('article');
        card.className = 'resource-card';
        const course = document.createElement('strong');
        course.textContent = item.course;
        const link = document.createElement('a');
        link.textContent = item.title; link.href = item.url;
        link.target = '_blank'; link.rel = 'noopener noreferrer';
        const description = document.createElement('p');
        description.textContent = personalized ? item.reason : item.description;
        card.append(course, link, description); list.append(card);
      }
    } catch {
      if (!dialog.open) return;
      mode.textContent = 'Не удалось загрузить материалы.';
      const retry = document.createElement('button');
      retry.className = 'secondary-button'; retry.textContent = 'Попробовать снова';
      retry.onclick = load; list.append(retry);
    }
  }
  load();
}
