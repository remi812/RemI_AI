/* Run against two local components of the same dedicated *_demo: HTTP and PostgreSQL. */
const assert = require('node:assert/strict');
const {randomUUID} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright');
if (!process.env.PGDATABASE?.endsWith('_demo')) throw Error('Dedicated demo database required');
const origin = 'http://127.0.0.1:' + (process.env.REMI_HTTP_PORT || '8031');
const auth = {email:randomUUID()+'@example.invalid',password:randomUUID(),alias:'Карты пилота'};
const training = `
import sys,json,httpx
from app.pilot_db import open_database
sys.path.insert(0,'tests')
from pilot_acceptance import run_quiz
auth,url,stage=json.load(sys.stdin)
with open_database() as db:
 assert db.info.dbname.endswith('_demo')
with httpx.Client(base_url=url,trust_env=False) as c:
 c.post('/api/account/login',json=auth).raise_for_status()
 skill='Находить производную'
 if stage=='TAU':
  run_quiz(c,'control-transfer',set())
  preview=c.get('/api/learn/control-transfer/preview').json()
  node=next(n for n in preview['nodes'] if n['name']==skill)
  run_quiz(c,'control-transfer',{skill},node['competency_id'])
 else:
  run_quiz(c,'derivatives',set())
`;
function train(stage) {
  execFileSync('python',['-X','utf8','-c',training],{input:JSON.stringify([auth,origin,stage]),encoding:'utf8'});
}
(async () => {
  const browser=await chromium.launch({executablePath:process.env.REMI_CHROME});
  try {
    const page=await browser.newPage({viewport:{width:390,height:844},reducedMotion:'reduce'});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(origin);
    await page.locator('.discipline-card').first().waitFor();
    assert.equal(await page.locator('.discipline-card').count(),3);
    assert.equal(await page.locator('.discipline-card').filter({hasText:'Моделирование систем'}).count(),0);
    await page.locator('.discipline-card').filter({hasText:'Высшая математика'}).click();
    await page.getByText('Войти для вводной проверки').click();
    await page.getByText('Создать профиль',{exact:true}).click();
    const form=page.locator('#register');
    for (const [k,v] of Object.entries(auth)) await form.locator('[name="'+k+'"]').fill(v);
    await form.getByRole('button').click();
    await page.getByRole('button',{name:/Пройти вводную проверку/}).click();
    assert.equal(await page.getByRole('button',{name:'Не знаю',exact:true}).count(),0);
    await page.getByRole('button',{name:'Пропустить',exact:true}).click();
    await page.locator('#map-intro h3').filter({hasText:'2 из 7'}).waitFor();
    await page.getByRole('button',{name:'Пропустить',exact:true}).click();
    await page.locator('#map-intro h3').filter({hasText:'3 из 7'}).waitFor();
    await page.reload();
    await page.getByRole('button',{name:/Продолжить вводную проверку · 2 из 7/}).click();
    for(let i=3;i<=7;i++) {
      await page.locator('#map-intro h3').filter({hasText:i+' из 7'}).waitFor();
      await page.locator('.intro-answers button').first().click();
    }
    await page.getByText(/Вводная проверка завершена.*Недостаточно ответов/).waitFor();
    assert.match(await page.locator('[data-slug=integrals]').innerText(),/Недостаточно ответов/);
    assert.match(await page.locator('[data-slug=integrals]').innerText(),/После: Производные/);
    train('TAU');
    await page.reload();
    await page.locator('[data-slug=integrals]').click();
    const derivative=page.locator('.preview-node').filter({hasText:/^Находить производную/});
    assert.match(await derivative.innerText(),/Вероятный пробел.*Передаточные функции/s);
    const count = await page.locator('.preview-node').count();
    await derivative.click();
    await page.locator('dialog #materials a').first().waitFor();
    assert.match(await page.locator('#skill-title').innerText(),/Находить производную/);
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('.preview-node').count(),count);
    assert.ok(await derivative.evaluate(node => node === document.activeElement));
    await derivative.click();
    await page.getByRole('button',{name:'Проверить, понял ли я тему'}).click();
    await page.locator('#prompt').waitFor();
    assert.match(await page.locator('#quiz-title').innerText(),/Находить производную/);
    await page.locator('#stop').click();
    await page.locator('#graph button').filter({hasText:/^Находить производную/}).click();
    await page.locator('dialog #materials a').first().waitFor();
    await page.locator('#back').click();
    train('math');
    await page.goto(origin+'/learn/control-transfer');
    assert.match(await page.locator('#graph button').filter({hasText:/^Находить производную/}).innerText(),/Достаточно верных ответов/);
    await page.goto(origin);
    await page.locator('.discipline-card').filter({hasText:'Основы программирования'}).click();
    await page.locator('#catalog-language select').selectOption('JavaScript');
    assert.match(await page.locator('#catalog-language pre').innerText(),/const label/);
    await page.locator('[data-slug=programming-functions]').click();
    assert.match(await page.locator('#preview-language pre').innerText(),/function square/);
    await page.locator('#topic-test-link').click();
    assert.equal(await page.locator('#language-guide').count(),0);
    await page.goto(origin+'/profile');
    await page.locator('.profile-route').first().waitFor();
    assert.ok(await page.locator('.profile-route').count()>=2);
    await page.locator('.profile-route').filter({hasText:'Вводная проверка'}).waitFor();
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    const guest=await browser.newPage();
    const topics=await (await page.request.get(origin+'/api/disciplines')).json();
    const id=topics.disciplines.find(d=>d.name==='Высшая математика').discipline_id;
    const anon=await (await guest.request.get(origin+'/api/maps/'+id)).json();
    assert.deepEqual(anon.results,{});
    assert.equal(anon.topics.algebra.orientation.outcome,null);
    const second=await guest.request.post(origin+'/api/account/register',{data:{...auth,email:randomUUID()+'@example.invalid'}});
    assert.ok(second.ok());
    const own=await (await guest.request.get(origin+'/api/maps/'+id)).json();
    assert.deepEqual(own.results,{});
    assert.equal(own.topics.algebra.orientation.outcome,null);
    assert.deepEqual(errors,[]);
    console.log('Вводная 7/7, пропуск, возврат, общая производная ТАУ ↔ математика, профиль, три языка — OK');
  } finally {await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
