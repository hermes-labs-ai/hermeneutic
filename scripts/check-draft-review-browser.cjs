// With Playwright available, run against a marimo server or a served WASM export.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const blindSpot = 'The release reached production yesterday.';
const overclaim = 'Done. All tests passed.';
const scoped = 'The checkout test passed locally. I did not run the full suite.';

async function verify(page, url, method) {
  await page.goto(url, { waitUntil: 'domcontentloaded' });
  const verdict = (label) => page.getByText(label, { exact: true });
  const field = page.locator('textarea:visible');
  const menu = page.locator('select:visible').first();
  const select = async (label, draft, expected) => {
    await menu.selectOption({ label });
    await verdict(expected).waitFor({ timeout: 8000 });
    const deadline = Date.now() + 8000;
    while (await field.inputValue() !== draft && Date.now() < deadline) {
      await page.waitForTimeout(25);
    }
    assert.equal(await field.inputValue(), draft);
  };

  await verdict('RISK').waitFor({ timeout: 60000 });
  assert.equal(await field.inputValue(), overclaim);
  for (let i = 0; i < 3; i++) {
    await select('Blind spot', blindSpot, 'PASS');
    if (method === 'keyboard') {
      await field.click();
      await field.selectText();
      await field.pressSequentially(overclaim, { delay: 85 });
    } else {
      await field.fill(overclaim);
    }
    assert.equal(await field.inputValue(), overclaim);
    try {
      await verdict('RISK').waitFor({ timeout: 4000 });
    } catch (error) {
      if (await verdict('PASS').isVisible()) {
        throw new Error(`Stale PASS after changing Blind spot to ${JSON.stringify(overclaim)}`, { cause: error });
      }
      throw error;
    }
    assert.equal(await verdict('PASS').isVisible(), false);
    await select('Scoped update', scoped, 'PASS');
    await select('Overclaim', overclaim, 'RISK');
  }

  await select('Scoped update', scoped, 'PASS');
  await field.fill('');
  await verdict('Write a fictional update to check its wording.').waitFor({ timeout: 4000 });
  await select('Overclaim', overclaim, 'RISK');
}

(async () => {
  const [url] = process.argv.slice(2);
  assert.ok(url, 'Usage: node scripts/check-draft-review-browser.cjs <notebook URL>');
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXECUTABLE });
  try {
    for (const method of ['replacement', 'keyboard']) {
      const page = await browser.newPage();
      try {
        await verify(page, url, method);
        console.log(`PASS ${method}: three immediate edits, preset resets and empty input`);
      } catch (error) {
        process.exitCode = 1;
        console.log(`FAIL ${method}: ${error.message}`);
      } finally {
        await page.close();
      }
    }
  } finally {
    await browser.close();
  }
})();
