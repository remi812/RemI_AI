// Run on a loopback *_demo fixture with synthetic admissions.
const assert = require('node:assert/strict');
const {randomUUID} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright');

if (process.env.PGHOST !== '127.0.0.1' || !process.env.PGDATABASE?.endsWith('_demo')) {
  throw Error('A dedicated local demo database is required');
}
const origin = 'http://127.0.0.1:'+process.env.REMI_HTTP_PORT;
(async () => {
  const browser = await chromium.launch({executablePath:process.env.REMI_CHROME});
  try {
    const page = await browser.newPage();
    await page.goto(origin);
    assert.equal(await page.locator('#catalog-search').count(),0);
    await page.locator('.discipline-card').filter({hasText:'Основы программирования'}).click();
    const example = await page.locator('#catalog-language').innerText();
    assert.doesNotMatch(example,/900|доставк/i);
    await page.locator('[data-slug=programming]').click();
    assert.doesNotMatch(await page.locator('#preview-language pre').innerText(),/range\(3\)/);

    const credentials = {email:randomUUID()+'@example.invalid',alias:'Преподаватель RC1',password:randomUUID()};
    assert.ok((await page.request.post(origin+'/api/account/register',{data:credentials})).ok());
    await page.request.post(origin+'/api/account/logout',{data:{}});
    for (const body of ['<b>503</b>', '']) {
      await page.route('**/api/account/support', route => route.fulfill({status:503,contentType:'text/html',body}),{times:1});
      await page.goto(origin+'/profile');
      await page.locator('#support button').waitFor();
      await page.locator('#credentials [name=email]').fill(credentials.email);
      await page.locator('#credentials [name=password]').fill(credentials.password);
      await page.locator('#credentials button').click();
      await page.locator('#dashboard').waitFor();
      await page.locator('#logout').click();
      await page.locator('#credentials').waitFor();
    }
    const grant = `import sys
from app.pilot_db import open_database
with open_database() as db:
    assert db.info.dbname.endswith("_demo")
    row=db.execute("INSERT INTO moderators(student_id,email,display_name) SELECT student_id,email,display_name FROM students WHERE email=%s RETURNING moderator_id",(sys.stdin.read(),)).fetchone()
    assert row`;
    execFileSync('python',['-c',grant],{input:credentials.email});
    assert.ok((await page.request.post(origin+'/api/account/login',{data:credentials})).ok());
    await page.goto(origin+'/learn/control');
    await page.locator('#moderate').click();
    const options = page.locator('#review-list option');
    await options.first().waitFor({state:'attached'});
    const routeCount = await options.count();
    await page.locator('#review-scope').selectOption('all');
    assert.ok(await options.count()>routeCount);
    await page.locator('#review-scope').selectOption('route');
    await page.locator('#review-phase').selectOption('retake');
    await page.locator('#review-status').selectOption('approved');
    await page.locator('#review-search').fill('Вычислять ошибку управления');
    assert.equal(await options.count(),3);
    await page.locator('#review-list').selectOption({index:1});
    assert.match(await page.locator('#review-detail').innerText(),/Повторный.*версия/);
    await page.locator('#review-status').selectOption('pending');
    assert.equal(await options.count(),0);
    assert.ok(await page.locator('#decisions').isHidden());
    const note = 'Учебная проверка связи 35 → 36 / '+randomUUID();
    await page.locator('#graph-note').fill(note);
    await Promise.all([page.waitForNavigation(), page.getByRole('button',{name:'Допустить карту',exact:true}).click()]);
    await page.locator('#moderate').click();
    await page.locator('#graph-latest').filter({hasText:note}).waitFor();
    console.log('Гостевые примеры, вход при HTML/пустом 503, фильтр до трёх версий и сохранённый комментарий OK');
  } finally { await browser.close(); }
})().catch(err => {console.error(err); process.exitCode = 1;});
