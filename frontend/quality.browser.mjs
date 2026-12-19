// Run after npm run build. All browser requests are intercepted locally.
import { chromium } from 'playwright-core'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { execFileSync } from 'node:child_process'
const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
const clear = path.resolve('public/sample-batch/sample-04-bisleri/back.jpg')
const blurred = process.env.R1_BLUR_FIXTURE && path.resolve(process.env.R1_BLUR_FIXTURE)
if (!blurred) throw new Error('Set R1_BLUR_FIXTURE to the path of a local unreadable image.')
function assess(file, side) {
  const output = execFileSync(python, ['-m', 'tests.quality_probe', file, side], {cwd:'../backend',encoding:'utf8'})
  return JSON.parse(output.trim().split('\n').at(-1))
}
const bad = assess(blurred,'front'), good = assess(clear,'front'), back = assess(clear,'back')
assert.equal(bad.status, 'RETAKE_REQUIRED')
assert.equal(good.status, 'READY')
const report = JSON.parse(fs.readFileSync('../backend/eval/r1_eval_report.json')).summary
const browser = await chromium.launch({channel:process.env.R1_BROWSER || 'chrome',headless:true})
try {
  const page = await browser.newPage()
  page.setDefaultTimeout(12000)
  page.on('pageerror', e => console.error(e.message))
  await page.addInitScript(() => localStorage.setItem('nyaya_vision_token','local-fixture'))
  let submitted = 0, assessments = 0
  await page.route('**/*', route => {
    const req = route.request()
    const url = new URL(req.url())
    if (url.host !== 'test.local') return route.abort()
    if (url.pathname === '/api/v1/auth/me') return route.fulfill({json:{
      role:'inspector',email:'qa@example.com',full_name:'Local Inspector',is_active:true
    }})
    if (url.pathname.endsWith('/r1-summary')) return route.fulfill({json:report})
    if (url.pathname.endsWith('/quality')) {
      assessments++
      const body = req.postDataBuffer()
      const candidate = body.includes(Buffer.from(path.basename(blurred))) ? bad : body.includes(Buffer.from('\r\n\r\nback\r\n')) ? back : good

      return route.fulfill({json:candidate})
    }
    if (url.pathname.includes('batches')) return route.fulfill({json:[]})
    if (url.pathname.startsWith('/api/')) {
      if(req.method()==='POST') submitted++
      return route.fulfill({json:{items:[],total:0}})
    }
    const file = path.resolve('dist', '.'+url.pathname)
    if (!file.startsWith(path.resolve('dist')+path.sep)) return route.abort()
    return route.fulfill({path:fs.existsSync(file)?file:'dist/index.html'})
  })
  await page.goto('http://test.local/r1')
  await page.getByText('R1 FIELD-LEVEL ACCURACY', {exact:true}).waitFor()
  const summary = page.locator('summary').filter({hasText:'R1 FIELD-LEVEL ACCURACY'})
  await summary.getByText(report.photos+'/50 photos').waitFor()
  assert.ok((await summary.innerText()).includes(report.correct+'/'+report.total))
  assert.ok((await summary.innerText()).includes(report.status))
  console.log('R1 report summary passed')
  for (const mode of ['single','batch']) {
    await page.goto('http://test.local/scan?mode='+mode)
    const picker = mode === 'single' ? page.locator('input[type=file][multiple]').last() : page.locator('input[type=file]').first()

    if (mode === 'batch') {
      await page.locator('input[type=file]').nth(1).setInputFiles(clear)
      await page.locator('img[src^="blob:"]').first().waitFor()
    }
    const count = assessments
    const readySide = mode === 'batch' ? await page.locator('img[src^="blob:"]').first().getAttribute('src') : null
    await picker.setInputFiles(blurred)
    const popup = page.getByRole('dialog').filter({hasText:'Retake Required'})
    await popup.waitFor()
    assert.match(await popup.innerText(), /FRONT/)
    if(mode==='batch') assert.match(await popup.innerText(), /Product 1/)
    if (readySide) assert.ok(await page.locator('img').evaluateAll((imgs,src)=>imgs.some(i=>i.src===src), readySide))
    const chosen = page.waitForEvent('filechooser')
    await popup.getByText('Retake / Upload Again').click()
    await (await chosen).setFiles(clear)
    await popup.waitFor({state:'hidden'})
    await page.locator('img[src^="blob:"]').first().waitFor()
    await page.waitForFunction(src => Array.from(document.images).some(i => i.src.startsWith('blob:') && i.src !== src), readySide)
    assert.equal(assessments-count,2)
    assert.equal(submitted,0)
    console.log(mode, 'retake, replacement and readable preview passed')
  }
} finally { await browser.close() }
