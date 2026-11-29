// Browser smoke test for the Revlytics web dashboard (local or deployed).
//   node web/tests/smoke.mjs <base-url> [screenshot-dir]
// Checks that full-scope figures equal the reconciled KPIs, that filters recompute them,
// that every tab renders without console errors, and saves screenshots.
import { createRequire } from 'node:module';
import assert from 'node:assert/strict';

const require = createRequire(process.env.PLAYWRIGHT_FROM || import.meta.url);
const { chromium } = require('@playwright/test');
const [base, shots] = process.argv.slice(2);
const browser = await chromium.launch({ channel: process.env.E2E_BROWSER_CHANNEL || undefined });
const page = await browser.newPage({ viewport: { width: 1360, height: 900 } });
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(e.message));
await page.goto(base, { waitUntil: 'networkidle' });
const tile = async (label) => (await page.locator('.tile', { hasText: label }).first().locator('.v').innerText()).trim();
const shot = async (name) => { if (shots) await page.screenshot({ path: `${shots}/revlytics-${name}.png`, fullPage: false }); };

// Executive, full scope = reconciled KPIs
await page.locator('#exec-tiles .tile').first().waitFor();
assert.equal(await page.locator('.tile', { hasText: 'Revenue' }).first().locator('.s').innerText(), 'R$15,419,773.75');
assert.equal(await tile('Delivered orders'), '96,478');
assert.equal(await tile('Average order value'), 'R$159.83');
assert.equal(await tile('Freight share'), '14.3%');
assert.equal(await tile('high-value'), '33.7%');
assert.equal(await tile('Unique customers'), '93,358');
await shot('01-executive');

// Filters recompute: Northeast only
await page.selectOption('#f-region', 'Northeast');
const neOrders = await tile('Delivered orders');
assert.notEqual(neOrders, '96,478');
await page.selectOption('#f-cat', { label: 'Health & Beauty' });
const neHb = await tile('Delivered orders');
assert.ok(Number(neHb.replace(/,/g, '')) < Number(neOrders.replace(/,/g, '')));
await shot('02-filtered-northeast-health-beauty');
await page.click('#f-reset');
assert.equal(await tile('Delivered orders'), '96,478');

// Delivery & reviews
await page.click('[data-tab="ops"]');
assert.equal(await tile('Late-delivery rate'), '6.77%');
assert.equal(await tile('1–2★ review rate'), '12.81%');
assert.equal(await tile('Late share of 1–2★'), '32.4%');
assert.equal(await tile('Average review score'), '4.156 / 5');
await shot('03-delivery-reviews');

// Products
await page.click('[data-tab="prod"]');
assert.equal(await tile('Categories reaching 80%'), '17');
assert.equal(await tile('Top 10 categories'), '62.4%');
await shot('04-products');

// Customers (full scope)
await page.click('[data-tab="cust"]');
assert.equal(await tile('Repeat-customer rate'), '3.00%');
assert.equal(await tile('Month-1 retention'), '0.48%');
await shot('05-customers');

// Experiment
await page.click('[data-tab="exp"]');
await page.locator('#t-exp table').waitFor();
assert.match(await page.locator('#t-exp').innerText(), /0\.806/);
await shot('06-experiment');

// KPI lineage
await page.click('[data-tab="kpi"]');
const reconRows = await page.locator('#t-recon tbody tr').count();
assert.equal(reconRows, 40);
assert.match(await page.locator('#kpi-prov').innerText(), /Mismatches: 0/);
await shot('07-kpi-lineage');

// Mobile layout
await page.setViewportSize({ width: 390, height: 844 });
await page.click('[data-tab="exec"]');
await shot('08-mobile');

assert.deepEqual(errors, [], 'console errors: ' + errors.join(' | '));
console.log(JSON.stringify({ ok: true, base, northeastOrders: neOrders, northeastHealthBeautyOrders: neHb, reconRows }));
await browser.close();
