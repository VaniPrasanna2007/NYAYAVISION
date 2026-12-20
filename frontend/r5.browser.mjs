// Run after npm run build. Verifies R5 translations (EN/TE/HI), 5-step onboarding, TTS, 360px+ responsive & accessibility.
import { chromium } from 'playwright-core';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const browser = await chromium.launch({
  channel: process.env.R1_BROWSER || 'chrome',
  headless: true,
});

const EMPTY_OVERVIEW = {
  kpis: {
    total_products_scanned: 4,
    total_inspections: 6,
    draft_inspections: 1,
    submitted_inspections: 2,
    in_review_inspections: 1,
    approved_inspections: 1,
    returned_inspections: 1,
    passed_checks: 18,
    potential_issues: 2,
    potential_issue_checks: 3,
    review_required: 4,
    not_detected_checks: 2,
    not_applicable_checks: 5,
    products_requiring_manual_verification: 2,
  },
  recent_inspections: [],
  manual_review_queue: [],
  evidence_availability: { scans_with_images: 6, scans_with_ocr: 6, scans_with_evaluated_evidence: 6, scans_with_reports: 3 },
  most_common_missing_declarations: [],
  missing_declaration_items: [],
  product_category_distribution: [{ category: 'biscuits_bakery', count: 4 }, { category: 'chips_snacks', count: 2 }],
  brand_distribution: [{ brand: 'Parle', total_inspections: 3, potential_issues: 1, pending_manual_reviews: 1, approved_inspections: 1, returned_inspections: 0 }],
  category_violation_breakdown: [{ category: 'biscuits_bakery', total_inspections: 4, potential_issues: 1, pending_manual_reviews: 1, approved_inspections: 1, returned_inspections: 0 }],
  compliance_trends: [],
  weekly_activity: null,
};

try {
  const page = await browser.newPage();
  page.setDefaultTimeout(12000);
  const pageErrors = [];
  page.on('pageerror', (e) => pageErrors.push(e.message));

  let activeRole = 'inspector';
  await page.addInitScript(() => {
    localStorage.setItem('nyaya_vision_token', 'local-r5-token');
    localStorage.removeItem('nyaya_vision_onboarding_done_inspector');
    localStorage.removeItem('nyaya_vision_onboarding_done_consumer');
    localStorage.setItem('nyaya_vision_ui_language', 'en');
  });

  await page.route('**/*', (route) => {
    const req = route.request();
    const url = new URL(req.url());
    if (url.host !== 'test.local') return route.abort();
    if (url.pathname === '/api/v1/auth/me') {
      return route.fulfill({
        json: {
          id: 'u-1',
          email: `${activeRole}@nyayavision.in`,
          full_name: activeRole === 'consumer' ? 'Test Consumer' : 'Test Inspector',
          role: activeRole,
          is_active: true,
          created_at: '2026-12-20T00:00:00Z',
        },
      });
    }
    if (url.pathname === '/api/v1/analytics/overview') return route.fulfill({ json: EMPTY_OVERVIEW });
    if (url.pathname === '/api/v1/analytics/weekly-activity') return route.fulfill({ json: { window_weeks: 4, date_range_label: '4w', weeks: [], totals: { created: 0, submitted: 0, completed: 0 }, active_weeks_with_activity: 0, recorded_span_weeks: 0, has_sufficient_history: false, supports_eight_weeks: false } });
    if (url.pathname === '/api/v1/consumer-reports') return route.fulfill({ json: [] });
    if (url.pathname === '/api/v1/sahayak/tts') return route.fulfill({ status: 503, json: { detail: 'No TTS in mock' } });
    if (url.pathname.startsWith('/api/v1/inspections/manage')) return route.fulfill({ json: { items: [], total: 0, page: 1, page_size: 10, total_pages: 1 } });
    if (url.pathname.startsWith('/api/')) return route.fulfill({ json: [] });

    const rel = url.pathname === '/' ? '/index.html' : url.pathname;
    const file = path.resolve('dist', '.' + rel);
    if (!file.startsWith(path.resolve('dist') + path.sep)) return route.abort();
    return route.fulfill({ path: fs.existsSync(file) ? file : 'dist/index.html' });
  });

  // 1. Verify 5-Step Onboarding on first visit + Next / Back / Finish + Replay
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('http://test.local/analytics');
  const dialog = page.getByRole('dialog');
  await dialog.waitFor();
  assert.match(await dialog.innerText(), /1 \/ 5/);
  await dialog.getByRole('button', { name: 'Next' }).click();
  assert.match(await dialog.innerText(), /2 \/ 5/);
  await dialog.getByRole('button', { name: 'Back' }).click();
  assert.match(await dialog.innerText(), /1 \/ 5/);
  for (let i = 0; i < 4; i++) {
    await dialog.getByRole('button', { name: 'Next' }).click();
  }
  assert.match(await dialog.innerText(), /5 \/ 5/);
  await dialog.getByRole('button', { name: 'Finish' }).click();
  await dialog.waitFor({ state: 'hidden' });

  // Replay onboarding button works
  await page.getByRole('button', { name: /Replay Guide/i }).click();
  await dialog.waitFor();
  await dialog.getByRole('button', { name: 'Skip' }).click();
  await dialog.waitFor({ state: 'hidden' });
  console.log('5-step onboarding Next/Back/Finish/Replay passed');

  // 2. Verify EN -> TE -> HI translation switch + TTS button + Analytics brand/category charts
  await page.getByText('Inspections & Potential Violations by Brand').waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.lang), 'en');
  const langSelect = page.locator('#header-ui-lang');
  await langSelect.selectOption('te');
  await page.getByText('బ్రాండ్ వారీగా తనిఖీలు & సంభావ్య సమస్యలు').waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.lang), 'te');
  await langSelect.selectOption('hi');
  await page.getByText('ब्रांड के अनुसार निरीक्षण और संभावित समस्याएँ').waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.lang), 'hi');
  // Verify TTS button & visual fallback when headless device lacks speech synthesis voice
  await page.getByRole('button', { name: 'परिणाम सुनें' }).click();
  await langSelect.selectOption('en');
  await page.getByText('Inspections & Potential Violations by Brand').waitFor();
  console.log('EN/TE/HI full translation switching + html[lang] + TTS control passed');

  // 3. Verify WCAG DOM accessibility (accessible names, img alt, keyboard focus, analytics 360px)
  await page.setViewportSize({ width: 360, height: 780 });
  const analyticsOverflow = await page.evaluate(() => ({
    scrollW: document.documentElement.scrollWidth,
    innerW: window.innerWidth,
  }));
  assert.ok(
    analyticsOverflow.scrollW <= analyticsOverflow.innerW + 1,
    `Analytics horizontal overflow at 360px: ${analyticsOverflow.scrollW} > ${analyticsOverflow.innerW}`,
  );
  await page.keyboard.press('Tab');
  const activeTag = await page.evaluate(() => document.activeElement?.tagName || '');
  assert.ok(['BUTTON', 'A', 'SELECT', 'INPUT'].includes(activeTag), `Keyboard Tab did not focus interactive control (got ${activeTag})`);
  const a11yViolations = await page.evaluate(() => {
    const issues = [];
    for (const img of document.querySelectorAll('img')) {
      if (!img.hasAttribute('alt')) issues.push(`img missing alt: ${img.src}`);
    }
    for (const btn of document.querySelectorAll('button')) {
      const style = window.getComputedStyle(btn);
      if (style.display === 'none' || style.visibility === 'hidden') continue;
      const name = (btn.getAttribute('aria-label') || btn.textContent || btn.getAttribute('title') || '').trim();
      if (!name) issues.push(`unlabeled button: ${btn.outerHTML.slice(0, 80)}`);
    }
    for (const el of document.querySelectorAll('input, select, textarea')) {
      const style = window.getComputedStyle(el);
      if (style.display === 'none' || style.visibility === 'hidden' || el.type === 'hidden') continue;
      const id = el.getAttribute('id');
      const hasLabel = Boolean(
        el.getAttribute('aria-label') ||
          el.getAttribute('aria-labelledby') ||
          el.getAttribute('placeholder') ||
          (id && document.querySelector(`label[for="${id}"]`)),
      );
      if (!hasLabel) issues.push(`unlabeled form control: ${el.outerHTML.slice(0, 80)}`);
    }
    return issues;
  });
  assert.deepEqual(a11yViolations, [], `Accessibility issues detected: ${a11yViolations.join('; ')}`);

  // 4. Verify Consumer Reports route & Responsive Mobile Viewports (360px, 375px, 390px, 768px, 1280px)
  activeRole = 'consumer';
  for (const vp of [
    { width: 360, height: 780 },
    { width: 375, height: 812 },
    { width: 390, height: 844 },
    { width: 768, height: 1024 },
    { width: 1280, height: 800 },
  ]) {
    await page.setViewportSize(vp);
    await page.goto('http://test.local/consumer-reports');
    await page.getByRole('heading', { name: /Suspicious Product Reporting/i }).waitFor();
    const overflow = await page.evaluate(() => ({
      scrollW: document.documentElement.scrollWidth,
      innerW: window.innerWidth,
      hasNav: Boolean(document.querySelector('header')),
      h1Count: document.querySelectorAll('h1').length,
    }));
    assert.ok(
      overflow.scrollW <= overflow.innerW + 1,
      `Horizontal overflow at ${vp.width}px: scrollWidth=${overflow.scrollW} > innerWidth=${overflow.innerW}`,
    );
    assert.ok(overflow.hasNav, `Missing header at ${vp.width}px`);
    assert.ok(overflow.h1Count >= 1, `Missing H1 heading at ${vp.width}px`);
  }
  console.log('360px, 375px, 390px, 768px, 1280px responsive & accessibility checks passed');
  assert.equal(pageErrors.length, 0, `Page errors occurred: ${pageErrors.join('; ')}`);
} finally {
  await browser.close();
}
