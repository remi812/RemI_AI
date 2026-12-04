'use strict';

const queue = document.getElementById('queue');
const statusLine = document.getElementById('status');
const refresh = document.getElementById('refresh');
async function load() {
  refresh.disabled = true;
  queue.replaceChildren();
  try {
    const response = await fetch('/api/course-suggestions/pending',{cache:'no-store'});
    if (!response.ok) throw Error('Не удалось загрузить очередь. Обновите список.');
    const courses = await response.json();
    statusLine.textContent = courses.length ? 'На рассмотрении: '+courses.length : 'Курсов на модерации пока нет.';
    for (const course of courses) {
      const card = document.createElement('article');
      card.className = 'resource-card';
      const topic = document.createElement('p');
      topic.textContent = [course.discipline,course.topic,course.skill].join(' · ');
      const link = document.createElement('a');
      link.textContent = course.title;
      link.href = course.url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      const controls = document.createElement('fieldset');
      for (const [decision,label] of [['approved','Одобрить'],['rejected','Отклонить']]) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'secondary-button';
        button.textContent = label;
        button.onclick = async () => {
          controls.disabled = true;
          try {
            const result = await fetch('/api/course-suggestions/'+course.course_id+'/decision',{
              method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({status:decision})
            });
            if (!result.ok) throw Error(result.status === 409 ? 'Курс уже рассмотрен. Обновите список.' : 'Не удалось сохранить решение.');
            await load();
          } catch (error) { statusLine.textContent = error.message; }
          finally { controls.disabled = false; }
        };
        controls.append(button);
      }
      card.append(link,topic,controls);
      queue.append(card);
    }
  } catch (error) { statusLine.textContent = error.message; }
  finally { refresh.disabled = false; }
}
refresh.onclick = load;
load();
