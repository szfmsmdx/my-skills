#!/usr/bin/env node
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { parseArgs } = require('node:util');

const AUTO_CHANNELS = ['msedge', 'chrome', 'chromium'];

class BrowserRuntimeError extends Error {
  constructor(code, message, attempts = []) {
    super(message);
    this.code = code;
    this.attempts = attempts;
  }
}

function loadPlaywright(playwrightModule = process.env.PLAYWRIGHT_MODULE || 'playwright') {
  const specifier = /^\.{1,2}[/\\]/.test(playwrightModule) ? path.resolve(playwrightModule) : playwrightModule;
  let moduleFile;
  try {
    moduleFile = require.resolve(specifier);
  } catch (error) {
    if (error.code !== 'MODULE_NOT_FOUND') {
      throw new BrowserRuntimeError('playwright_load_failed', `Cannot resolve Playwright at ${playwrightModule}: ${error.message}`);
    }
    throw new BrowserRuntimeError('playwright_missing', `Cannot find Playwright at ${playwrightModule}. Run python scripts/setup.py or set --playwright-module to a working installation.`);
  }
  try {
    const { chromium } = require(moduleFile);
    if (typeof chromium?.launch !== 'function') {
      throw new Error('Missing the Playwright Chromium API.');
    }
    return { chromium, moduleFile };
  } catch (error) {
    throw new BrowserRuntimeError('playwright_load_failed', `Cannot load Playwright at ${playwrightModule}: ${error.message}`);
  }
}

async function selectBrowser({ channel = 'auto', launchOptions, onAttempt }, launch) {
  const candidates = channel === 'auto' ? AUTO_CHANNELS : [channel];
  const attempts = [];
  for (const candidate of candidates) {
    onAttempt?.(candidate);
    // With no channel argument, Playwright uses its managed headless Chromium.
    const options = candidate === 'chromium' ? launchOptions : { ...launchOptions, channel: candidate };
    try {
      const browser = await launch(options);
      return { browser, channel: candidate, attempts };
    } catch (error) {
      const message = error?.message || String(error);
      const missing = /Chromium distribution '[^']+' is not found|Executable doesn't exist at /i.test(message);
      const libraryError = message.match(/error while loading shared libraries:[^\r\n]+/i)?.[0];
      const summary = message.split(/\r?\n/, 1)[0];
      attempts.push({
        channel: candidate,
        code: missing ? 'browser_missing' : 'browser_launch_failed',
        message: missing ? 'Browser executable is not installed.' : libraryError || summary,
      });
    }
  }
  const missing = attempts.every(attempt => attempt.code === 'browser_missing');
  const details = attempts.map(attempt => `${attempt.channel}: ${attempt.message}`).join('\n');
  const install = 'Install Playwright Chromium with node scripts/browser_runtime.cjs --install-chromium, using the same --playwright-module if specified.';
  const action = candidates.includes('chromium') ? install : `Install the selected browser or use --channel auto. ${install}`;
  throw new BrowserRuntimeError(
    missing ? 'browser_missing' : 'browser_launch_failed',
    `${missing ? `No requested browser was found. ${action}` : 'Browser launch failed. For process details, set DEBUG=pw:browser and retry.'}\n${details}`,
    attempts,
  );
}

async function launchBrowser({ channel, playwrightModule, contextOptions = {}, timeout = 30_000, onAttempt }) {
  const { chromium } = loadPlaywright(playwrightModule);
  const { browser: session, ...selection } = await selectBrowser({
    channel,
    launchOptions: { headless: true, timeout },
    onAttempt,
  }, async options => {
    const browser = await chromium.launch(options);
    try {
      const context = await browser.newContext(contextOptions);
      const page = await context.newPage();
      await page.goto('about:blank', { timeout: 5_000 });
      return { browser, page };
    } catch (error) {
      await browser.close().catch(() => {});
      throw error;
    }
  });
  return { ...session, ...selection };
}

async function checkBrowser({ channel, playwrightModule }) {
  const { browser, ...selection } = await launchBrowser({ channel, playwrightModule, timeout: 10_000 });
  const version = browser.version();
  await browser.close();
  return { status: 'passed', version, channel: selection.channel, attempts: selection.attempts };
}

function installChromium(playwrightModule) {
  const { moduleFile } = loadPlaywright(playwrightModule);
  let directory = path.dirname(moduleFile);
  while (true) {
    const manifestPath = path.join(directory, 'package.json');
    if (fs.existsSync(manifestPath)) {
      const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
      const executable = manifest.bin?.[manifest.name];
      if (['playwright', 'playwright-core'].includes(manifest.name) && executable) {
        const result = spawnSync(process.execPath, [path.join(directory, executable), 'install', 'chromium'], { stdio: 'inherit' });
        if (result.error) throw result.error;
        return result.status ?? 1;
      }
    }
    const parent = path.dirname(directory);
    if (parent === directory) break;
    directory = parent;
  }
  throw new BrowserRuntimeError('playwright_load_failed', 'Cannot locate the selected Playwright package CLI. Set --playwright-module to the package installation.');
}

async function main() {
  const { values } = parseArgs({
    options: {
      check: { type: 'boolean' },
      'install-chromium': { type: 'boolean' },
      channel: { type: 'string' },
      'playwright-module': { type: 'string' },
    },
  });
  if (Boolean(values.check) === Boolean(values['install-chromium'])) {
    throw new Error('Choose --check or --install-chromium.');
  }
  const playwrightModule = values['playwright-module'];
  if (values.check) {
    console.log(JSON.stringify(await checkBrowser({ channel: values.channel, playwrightModule })));
  } else {
    process.exitCode = installChromium(playwrightModule);
  }
}

if (require.main === module) {
  main().catch(error => {
    const code = error instanceof BrowserRuntimeError ? error.code : 'runtime_error';
    const result = JSON.stringify({ status: 'failed', code, message: error.message, attempts: error.attempts || [] });
    if (process.argv.includes('--check')) console.log(result);
    else console.error(error.message);
    process.exitCode = code.startsWith('playwright_') ? 2 : 1;
  });
}

module.exports = { launchBrowser };
