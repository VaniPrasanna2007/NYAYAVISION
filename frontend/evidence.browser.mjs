import fs from 'node:fs'
import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'

const [port,cases,email,password] = JSON.parse(fs.readFileSync(0,'utf8'))
const origin = 'http://127.0.0.1:'+port
const browser = await chromium.launch({channel:process.env.R1_BROWSER || 'chrome',headless:true})
try {
  const page = await browser.newPage()
  const login = await page.request.post(origin+'/api/v1/auth/login',{data:{email,password}})
  assert.equal(login.status(),200)
  await page.addInitScript(token=>localStorage.setItem('nyaya_vision_token',token),(await login.json()).access_token)
  await page.route('**/*', route => route.request().url().startsWith(origin+'/') ? route.continue() : route.abort())
  for (const [id,label,name] of cases) {
    await page.goto(origin+'/inspections/'+encodeURIComponent(id)+'/evidence')
    await page.getByText(name,{exact:true}).first().waitFor()
    await page.getByText('C. Rule Assessment',{exact:true}).waitFor()
    await page.getByRole('button',{name:/All OCR|OCR & Declarations/}).first().click()
    await page.getByText(/EXTRACTED/).first().waitFor()
    await page.waitForFunction(()=>Array.from(document.images).some(i=>i.naturalWidth>150 && i.src.startsWith('blob:')) ||
        Array.from(document.querySelectorAll('canvas')).some(c=>c.width>150 && c.height>100))
    await page.getByRole('button',{name:/^(Rules|Legal Assessment) \([1-9]/}).first().click()
    await page.getByText(/Rule 6/).first().waitFor()
    console.log(label,'PASS: original preview, OCR fields, confidence and rules')
  }
} finally { await browser.close() }
