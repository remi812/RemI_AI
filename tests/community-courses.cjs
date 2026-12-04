const assert = require('node:assert/strict');
const {randomUUID} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright');

(async () => {
  assert.ok(process.env.PGDATABASE?.endsWith('_demo'));
  const base = 'http://127.0.0.1:'+process.env.REMI_HTTP_PORT;
  const browser = await chromium.launch({executablePath:process.env.REMI_CHROME});
  try {
    async function account(teacher) {
      const page = await browser.newPage({viewport:{width:390,height:844}});
      const email = randomUUID()+'@example.invalid';
      const response = await page.request.post(base+'/api/account/register',
        {data:{email,password:randomUUID(),alias:teacher?'Преподаватель':'Ученик'}});
      assert.ok(response.ok());
      if (teacher) execFileSync('python',['-X','utf8','tests/course_test_role.py'],{input:email});
      await page.goto(base+'/profile');
      await page.locator('#settings').waitFor();
      return page;
    }
    const student = await account(false), teacher = await account(true);
    assert.equal(await student.getByRole('link',{name:'Кабинет преподавателя'}).count(),0);
    assert.equal((await student.goto(base+'/moderator/courses')).status(),403);
    await student.goto(base+'/learn/control');
    const node = student.locator('#graph button').first();
    await node.click();
    const dialog = student.locator('dialog');
    const skill = await dialog.locator('h3').innerText();
    const title = 'Практикум '+randomUUID(), declined = 'Сборник '+randomUUID();
    await dialog.getByText('Предложить курс к этой теме').click();
    for (const name of [title,declined]) {
      await dialog.getByLabel('Название курса').fill(name);
      await dialog.getByLabel('Ссылка на курс').fill('https://example.invalid/'+randomUUID());
      const posted = student.waitForResponse(r=>r.url().endsWith('/api/course-suggestions')&&r.request().method()==='POST');
      await dialog.getByRole('button',{name:'Отправить на модерацию'}).click();
      assert.equal((await posted).status(),201);
      await dialog.getByText('Курс на модерации.',{exact:true}).waitFor();
    }
    await dialog.getByRole('button',{name:'Закрыть'}).click();
    await node.click();
    await dialog.locator('#mode').filter({hasNotText:'Загружаем'}).waitFor();
    assert.equal(await dialog.getByRole('link',{name:title}).count(),0);
    await teacher.getByRole('link',{name:'Кабинет преподавателя'}).click();
    for (const [name,action] of [[title,'Одобрить'],[declined,'Отклонить']]) {
      const card = teacher.locator('#queue article').filter({hasText:name});
      assert.ok((await card.innerText()).includes(skill));
      await Promise.all([
        teacher.waitForResponse(r=>r.url().endsWith('/pending')),
        card.getByRole('button',{name:action}).click()
      ]);
      await card.waitFor({state:'detached'});
    }
    await dialog.getByRole('button',{name:'Закрыть'}).click();
    await node.click();
    await dialog.getByRole('link',{name:title}).waitFor();
    assert.equal(await dialog.getByRole('link',{name:declined}).count(),0);
    console.log('Chrome: student, protected teacher cabinet, approval/rejection and topic panel OK');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
