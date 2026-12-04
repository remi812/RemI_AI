const {chromium} = require('playwright');
const {randomUUID} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
if (!process.env.PGDATABASE?.endsWith('_demo')) throw Error('Use the dedicated demo database');
const origin = 'http://127.0.0.1:'+process.env.REMI_HTTP_PORT;
async function tabTo(page,selector) {
  for(let i=0;i<100;i++) {
    if(await page.locator(selector).evaluate(el=>el===document.activeElement)) return;
    await page.keyboard.press('Tab');
  }
  throw Error('Keyboard could not reach '+selector);
}
async function press(page,selector) {await tabTo(page,selector);await page.keyboard.press('Enter');}
async function fits(page) {assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow '+page.url());}
async function quiz(page,bank,weak) {
 const seen=[];
 for (;;) {
   await page.waitForFunction(()=>document.activeElement.id==='prompt');
   await fits(page);
   const text=await page.locator('#prompt').innerText();
   assert.ok(!seen.includes(text));
   seen.push(text);
   const entry=bank[text];
   const radios=page.locator('#answers input[type=radio]');
   const right = typeof weak === 'function' ? weak(entry,await radios.count()) : entry.name!==weak;
   await page.keyboard.press('Tab');
   if(await radios.count()) {
     const choices=await radios.evaluateAll(nodes=>nodes.map(n=>n.value));
     const desired=choices.find(value=>(value===entry.key)===right);
     for(let i=0;i<choices.length && await page.evaluate(()=>document.activeElement.value)!==desired;i++)
       await page.keyboard.press('ArrowDown');
     assert.equal(await page.evaluate(()=>document.activeElement.value),desired);
     await page.keyboard.press('Space');
   } else {
     await page.keyboard.insertText(right?entry.key.split('|')[0]:'999');
   }
   await press(page,'#answer-form button');
   await page.waitForFunction(()=>document.activeElement.id==='feedback');
   assert.equal(await page.locator('#feedback').innerText(),right?'Верно':'Неверно');
   const done=(await page.locator('#continue').innerText()).includes('карту');
   await press(page,'#continue');
   if(done) break;
 }
 await page.waitForFunction(()=>document.activeElement.id==='map-title');
 return seen;
}
async function main() {
 const sql=`from app.pilot_db import open_database
import json
with open_database() as db:
    rows=db.execute("SELECT q.question_text,q.expected_answer AS key,c.name FROM approved_pilot_questions q JOIN competencies c USING(competency_id)")
    print(json.dumps({r["question_text"]:r for r in rows}))`;
 const bank=JSON.parse(execFileSync('python',['-c',sql],{encoding:'utf8'}));
 const browser = await chromium.launch({executablePath:process.env.REMI_CHROME});
 try {
  for(const width of [320,390]) {
   const page = await browser.newPage({viewport:{width,height:840},reducedMotion:'reduce'});
   await page.goto(origin);
   const model = '.discipline-card:has-text("Моделирование")';
   await page.locator(model).waitFor(); await press(page,model);
   const topic = '.topic-map-node';
   await page.locator(topic).first().waitFor(); await fits(page);
   assert.ok((await page.locator(topic).first().boundingBox()).width>=180);
   assert.ok(await page.locator(topic).first().evaluate(el => el === document.activeElement));
   await press(page,topic); await page.locator('.preview-goal').waitFor(); await fits(page);
   assert.equal(await page.locator('#preview-list').count(),0);
   assert.ok(await page.locator('.preview-node').count()>1);
   await press(page,'#topic-back'); assert.ok(await page.locator(topic).evaluate(el=>el===document.activeElement));
   await page.route('**/api/learn/control/preview',r=>r.fulfill({status:503,json:{detail:'Сервис временно недоступен.'}}),{times:1});
   await press(page,'#close-topics');
   await press(page,'.discipline-card:has-text("Теория автоматического управления")');
   const control='[data-slug="control"]';
   await page.locator(control).waitFor(); await press(page,control);
   // Retry in place, keeping the selected discipline and topic.
   await page.getByText(/Не удалось загрузить карту темы/).waitFor();
   await press(page,'#topic-preview-message button');await page.locator('#topic-test-link').waitFor();
   await page.route('**/api/learn/control/preview',r=>r.fulfill({status:503,json:{detail:'Сервис временно недоступен.'}}),{times:1});
   await press(page,'#topic-test-link'); await page.getByRole('alert').filter({hasText:'недоступен'}).waitFor();
   assert.equal(await page.locator('#auth').isVisible(),false);
   await press(page,'#retry-page'); await page.locator('#auth').waitFor();
   await tabTo(page,'input[name=email]');await page.keyboard.type(randomUUID()+'@example.invalid');
   await page.keyboard.press('Tab');await page.keyboard.type(randomUUID());
   await page.keyboard.press('Tab');await page.keyboard.insertText('А'.repeat(100));
   await press(page,'button[value=register]');await page.locator('#start').waitFor();
   await press(page,'#start');await page.locator('#prompt').waitFor();
   assert.equal(await page.evaluate(()=>document.activeElement.id),'prompt');
   const initial=await quiz(page,bank,'Вычислять ошибку управления');
   await press(page,'#next-skill'); await page.locator('#materials a').first().waitFor();
   assert.match(await page.locator('#materials').innerText(),/0 из 2/);
   await press(page,'#retake');
   const again=await quiz(page,bank,null);
   assert.ok(again.length>=2 && again.every(q=>!initial.includes(q)));
   assert.match(await page.locator('#change-result').innerText(),/Достаточно верных ответов/);
   const skill = 'Вычислять ошибку управления';
   await page.locator('#graph button').filter({hasText:skill}).click();
   await page.locator('#retake').waitFor();
   assert.match(await page.locator('#mode').innerText(),/Новых заданий в банке: 1.*частичная проверка/);
   await press(page,'#retake');
   const partial = await quiz(page,bank,width === 320 ? skill : null);
   assert.equal(partial.length,1);
   const report = await page.locator('#change-result').innerText();
   assert.ok(report.includes('Частичная попытка · '+(width === 320 ? 0 : 1)+' из 1.'),report);
   assert.match(report,/Действующая оценка · Достаточно верных ответов \(2 из 2\)/);
   assert.match(await page.locator('#graph button').filter({hasText:skill}).innerText(),/2 из 2/);
   console.log(width+' px: '+report);
   assert.equal(await page.locator('#dependencies,#skill-list,#later-steps').count(),0); await fits(page);
   await press(page,'a[href="/profile"]');await page.locator('#routes a').waitFor();await fits(page);
   await page.goto(origin+'/learn/programming-conditions');
   await page.locator('#start').click();
   assert.equal(await page.locator('#language-guide').count(),0);
   await quiz(page,bank,(_entry, choices) => choices > 0);
   assert.match(await page.locator('#next-text').innerText(),/простого условного выражения Python.*без ответов: 3/);
   assert.match(await page.locator('#graph .goal').innerText(),/2 из 3/);
   await page.goto(origin+'/learn/programming');
   await page.locator('#start').click();
   await page.locator('#prompt').waitFor();
   const question = await page.locator('#prompt').innerText();
   assert.doesNotMatch(await page.locator('main').innerText(),/Перебираем числа от 0 до 2|программирование на примере/i);
   await page.goto(origin+'/profile');
   await page.locator('#resume-route').filter({hasText:'Продолжить проверку'}).click();
   await page.locator('#prompt').waitFor();
   assert.equal(await page.locator('#prompt').innerText(),question);
   await page.goto(origin+'/profile');
   await page.locator('#logout').click();
   await page.route('**/api/account/support', route => route.fulfill({status:503,contentType:'text/html',body:'<p>503</p>'}));
   await page.reload(); await page.locator('#credentials').waitFor();
   await page.getByText('Не удалось загрузить контакт поддержки.',{exact:false}).first().waitFor();
   assert.doesNotMatch(await page.locator('body').innerText(),/Unexpected token|JSON/);
   await page.close();console.log(width+' px: каталог, обзор, отказ и повтор, клавиатура, карта и профиль');
  }
 } finally {await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
