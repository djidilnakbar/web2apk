// Peluncur untuk panel Node.js: mencari Python 3.10+ lalu menjalankan main.py.
// Jika panel tidak punya Python, Python portabel diunduh sekali ke tools/python.
'use strict';
const { spawn, spawnSync } = require('child_process');
const crypto = require('crypto');
const fs = require('fs');
const https = require('https');
const path = require('path');

const ROOT = __dirname;
const TOOLS = path.join(ROOT, 'tools');
const HOME = path.join(TOOLS, 'python');
const PORTABLE = path.join(HOME, 'bin', 'python3');
const URL = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261215/'
  + 'cpython-3.12.16%2B20261215-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz';
const SHA256 = '482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad';

const say = (text) => console.log(`  [siapkan] ${text}`);

function usable(cmd) {
  const test = 'import sys,ssl,zipfile,tarfile; sys.exit(sys.version_info < (3,10))';
  return spawnSync(cmd, ['-c', test], { stdio: 'ignore' }).status === 0;
}

function download(url, dest, hops = 0) {
  return new Promise((resolve, reject) => {
    const req = https.get(url, { headers: { 'User-Agent': 'web2apk-panel' } }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location && hops < 5) {
        res.resume();
        return resolve(download(res.headers.location, dest, hops + 1));
      }
      if (res.statusCode !== 200) {
        res.resume();
        return reject(new Error(`HTTP ${res.statusCode}`));
      }
      const hash = crypto.createHash('sha256');
      const file = fs.createWriteStream(dest);
      res.on('data', (chunk) => hash.update(chunk));
      res.on('error', reject);
      res.on('aborted', () => reject(new Error('unduhan terputus')));
      file.on('error', reject);
      file.on('finish', () => resolve(hash.digest('hex')));
      res.pipe(file);
    });
    req.setTimeout(60000, () => req.destroy(new Error('waktu unduh habis')));
    req.on('error', reject);
  });
}

async function installPython() {
  if (process.platform !== 'linux' || process.arch !== 'x64') {
    throw new Error('Butuh server Linux x86_64 (AMD64).');
  }
  say('Python tidak ada di panel, mengunduh Python portabel (sekali saja) ...');
  fs.mkdirSync(TOOLS, { recursive: true });
  const archive = path.join(TOOLS, 'python.tar.gz');
  const temp = path.join(TOOLS, 'python.tmp');
  try {
    if (await download(URL, archive) !== SHA256) throw new Error('Berkas Python rusak.');
    fs.rmSync(temp, { recursive: true, force: true });
    fs.mkdirSync(temp);
    if (spawnSync('tar', ['-xzf', archive, '-C', temp], { stdio: 'inherit' }).status !== 0) {
      throw new Error('Gagal mengekstrak Python (cek sisa disk).');
    }
    fs.rmSync(HOME, { recursive: true, force: true });
    fs.renameSync(path.join(temp, 'python'), HOME);
  } finally {
    fs.rmSync(archive, { force: true });
    fs.rmSync(temp, { recursive: true, force: true });
  }
}

async function findPython() {
  for (const cmd of [PORTABLE, 'python3', 'python']) {
    if (usable(cmd)) return cmd;
  }
  await installPython();
  if (!usable(PORTABLE)) throw new Error('Python portabel tidak bisa dijalankan. Pakai image berbasis Debian.');
  return PORTABLE;
}

async function main() {
  const python = await findPython();
  const child = spawn(python, ['-u', path.join(ROOT, 'main.py')], { cwd: ROOT, stdio: 'inherit' });
  for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => child.kill('SIGTERM'));
  child.on('error', (e) => { console.error(`  [gagal] ${e.message}`); process.exit(1); });
  child.on('exit', (code) => process.exit(code === null ? 0 : code));
}

main().catch((e) => {
  console.error(`  [gagal] ${e.message}`);
  process.exit(1);
});
