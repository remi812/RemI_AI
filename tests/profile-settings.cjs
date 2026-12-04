const assert = require('node:assert/strict');
const fs = require('node:fs');
const {randomUUID} = require('node:crypto');
const {chromium} = require('playwright');

(async () => {
  assert.ok(process.env.PGDATABASE?.endsWith('_demo') && process.env.REMI_TEST_MAILFILE);
  const browser = await chromium.launch({executablePath:process.env.REMI_CHROME});
  try {
    const page = await browser.newPage({viewport:{width:390,height:844}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const email = randomUUID()+'@example.invalid', address = randomUUID()+'@example.invalid';
    const old = randomUUID(), password = randomUUID();
    await page.goto('http://127.0.0.1:'+process.env.REMI_HTTP_PORT+'/profile');
    async function submit(id, values) {
      const form = page.locator('#'+id);
      for (const [name,value] of Object.entries(values)) await form.locator('[name="'+name+'"]').fill(value);
      await form.getByRole('button').click();
    }
    await page.getByText('Создать профиль',{exact:true}).click();
    await submit('register',{email,password:old,alias:'Ученик'});
    await page.getByText('Сменить пароль',{exact:true}).click();
    await submit('change-password',{old_password:password,password});
    await page.getByText('Текущий пароль введён неверно.').waitFor();
    await submit('change-password',{old_password:old,password});
    await page.getByText(/Пароль изменён/).waitFor();
    await page.getByText('Сменить почту',{exact:true}).click();
    await submit('change-email',{old_password:password,email:address});
    await page.getByText(/Код отправлен на новую почту/).waitFor();
    assert.equal(await page.locator('#current-email').textContent(), email);
    const mail = JSON.parse(fs.readFileSync(process.env.REMI_TEST_MAILFILE,'utf8'));
    assert.equal(mail.address,address);
    await submit('confirm-email',{token:mail.code});
    await page.locator('#current-email').filter({hasText:address}).waitFor();
    await page.locator('#logout').click();
    await submit('credentials',{email:address,password});
    await page.locator('#current-email').filter({hasText:address}).waitFor();
    assert.deepEqual(errors,[]);
    console.log('Chrome: password validation, email delivery to test mailbox, confirmation and login OK');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
