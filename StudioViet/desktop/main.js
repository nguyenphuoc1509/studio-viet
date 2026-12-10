// Studio Viet Desktop - Electron main process
const { app, BrowserWindow, ipcMain, session, shell, clipboard } = require('electron');
const path = require('path');
const fs = require('fs');
const net = require('net');
const { spawn } = require('child_process');

const ROOT = path.resolve(__dirname, '..');            // Documents\StudioViet
const DOCS = path.resolve(ROOT, '..');                 // Documents
const SAN = path.join(DOCS, 'SanDeTai-TQ');
const WIN = process.platform === 'win32';
const py = (venv) => path.join(venv, WIN ? 'Scripts/python.exe' : 'bin/python');
const PY_SAN = py(path.join(SAN, '.venv'));
const PY_STUDIO = py(path.join(DOCS, 'VoiceAI-Local', 'VieNeu-TTS', '.venv'));
const IDEAS = path.join(ROOT, 'y_tuong.json');
const LOG = path.join(__dirname, 'loi.log');
function logf(...a) {
  try { fs.appendFileSync(LOG, `[${new Date().toISOString()}] ${a.join(' ')}\n`, 'utf-8'); } catch (_) { /* bo qua */ }
}
process.on('uncaughtException', (e) => logf('MAIN uncaught:', e && e.stack || e));
process.on('unhandledRejection', (e) => logf('MAIN rejection:', e && e.stack || e));

let win = null;
let studioProc = null;
let scanning = false;

function cleanUA() {
  return session.defaultSession.getUserAgent()
    .replace(/ Electron\/\S+/, '').replace(/ studio-viet-desktop\/\S+/, '');
}

function createWindow() {
  win = new BrowserWindow({
    width: 1500, height: 920, minWidth: 1100, minHeight: 700,
    backgroundColor: '#0f1115', title: 'Studio Việt',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true, nodeIntegration: false, webviewTag: true, sandbox: false,
    },
  });
  win.webContents.on('preload-error', (_e, p, err) => logf('PRELOAD error', p, err && err.stack || err));
  win.webContents.on('console-message', (...args) => {
    const d = args[0] && typeof args[0] === 'object' && 'message' in args[0] ? args[0] : { level: args[1], message: args[2], lineNumber: args[3] };
    if (d.level === 'error' || d.level >= 2) logf('UI', d.message, 'dong', d.lineNumber);
  });
  win.webContents.on('render-process-gone', (_e, d) => logf('UI crash', JSON.stringify(d)));
  win.webContents.on('before-input-event', (_e, i) => { if (i.type === 'keyDown' && i.key === 'F12') win.webContents.toggleDevTools(); });
  win.loadFile(path.join(__dirname, 'index.html'));
}

app.whenReady().then(() => {
  logf('Khoi dong, Electron', process.versions.electron);
  const ua = cleanUA();
  app.userAgentFallback = ua;
  // Phien trinh duyet rieng, luu dang nhap Douyin giua cac lan mo
  session.fromPartition('persist:douyin').setUserAgent(ua);
  createWindow();
});

// Link mo tab moi ben trong webview -> mo ngay trong khung do
app.on('web-contents-created', (_e, wc) => {
  if (wc.getType() === 'webview') {
    wc.setWindowOpenHandler(({ url }) => {
      if (/^https?:/.test(url)) wc.loadURL(url);
      return { action: 'deny' };
    });
  }
});

app.on('window-all-closed', () => {
  if (studioProc) killTree(studioProc);
  app.quit();
});

function killTree(p) {
  try {
    if (WIN) spawn('taskkill', ['/T', '/F', '/PID', String(p.pid)]);
    else p.kill();
  } catch (_) { /* bo qua */ }
}

function portOpen(port) {
  return new Promise((res) => {
    const s = net.connect(port, '127.0.0.1');
    s.once('connect', () => { s.destroy(); res(true); });
    s.once('error', () => res(false));
    s.setTimeout(800, () => { s.destroy(); res(false); });
  });
}

// ---------------- De tai ----------------
ipcMain.handle('topics:get', () => {
  const f = path.join(SAN, 'ket_qua', 'de_tai_moi.json');
  if (!fs.existsSync(f)) return { luc: null, chu_de: [], ds: [] };
  try { return JSON.parse(fs.readFileSync(f, 'utf-8')); }
  catch (e) { return { luc: null, chu_de: [], ds: [], loi: String(e) }; }
});

ipcMain.handle('topics:scan', () => new Promise((resolve) => {
  if (scanning) return resolve({ ok: false, msg: 'Đang quét...' });
  if (!fs.existsSync(PY_SAN)) return resolve({ ok: false, msg: 'Chưa cài SanDeTai-TQ (chạy SanDeTai-TQ\\1_CaiDat.bat).' });
  scanning = true;
  const p = spawn(PY_SAN, ['san_de_tai.py', '--khong-mo'], { cwd: SAN, windowsHide: true,
    env: { ...process.env, PYTHONIOENCODING: 'utf-8' } });
  const send = (d) => win && win.webContents.send('scan:log', d.toString());
  p.stdout.on('data', send);
  p.stderr.on('data', send);
  p.on('close', (code) => { scanning = false; resolve({ ok: code === 0, msg: code === 0 ? 'Xong' : `Lỗi (mã ${code})` }); });
}));

// ---------------- Studio (thuyet minh & vietsub) ----------------
ipcMain.handle('studio:start', async () => {
  if (await portOpen(7861)) return { ok: true };
  if (!fs.existsSync(PY_STUDIO)) return { ok: false, msg: 'Chưa cài VoiceAI-Local / StudioViet.' };
  if (!studioProc) {
    studioProc = spawn(PY_STUDIO, ['app.py'], { cwd: ROOT, windowsHide: true,
      env: { ...process.env, STUDIO_NO_BROWSER: '1', PYTHONIOENCODING: 'utf-8' } });
    studioProc.on('close', () => { studioProc = null; });
  }
  for (let i = 0; i < 120; i++) {
    if (await portOpen(7861)) return { ok: true };
    await new Promise((r) => setTimeout(r, 1000));
  }
  return { ok: false, msg: 'Không khởi động được (quá 2 phút).' };
});

// ---------------- Y tuong ----------------
const readIdeas = () => { try { return JSON.parse(fs.readFileSync(IDEAS, 'utf-8')); } catch (_) { return []; } };
const writeIdeas = (ds) => fs.writeFileSync(IDEAS, JSON.stringify(ds, null, 1), 'utf-8');
ipcMain.handle('ideas:list', () => readIdeas());
ipcMain.handle('ideas:save', (_e, it) => {
  const ds = readIdeas();
  const i = ds.findIndex((x) => x.id === it.id);
  if (i >= 0) ds[i] = { ...ds[i], ...it }; else ds.unshift({ ...it, id: Date.now().toString(36), ngay: new Date().toISOString().slice(0, 10) });
  writeIdeas(ds);
  return ds;
});
ipcMain.handle('ideas:delete', (_e, id) => { const ds = readIdeas().filter((x) => x.id !== id); writeIdeas(ds); return ds; });
ipcMain.handle('ideas:export', () => {
  const ds = readIdeas();
  const q = (s) => `"${String(s ?? '').replace(/"/g, '""')}"`;
  const csv = '﻿Ngày,Trạng thái,Tiêu đề Việt,Tiêu đề gốc,Nền tảng,Chủ đề,Ghi chú,Link\n' +
    ds.map((x) => [x.ngay, x.trang_thai, x.vi, x.zh, x.nen_tang, (x.chu_de || []).join('; '), x.ghi_chu, x.url].map(q).join(',')).join('\n');
  const f = path.join(ROOT, 'y_tuong.csv');
  fs.writeFileSync(f, csv, 'utf-8');
  shell.showItemInFolder(f);
  return f;
});

ipcMain.handle('open:external', (_e, url) => shell.openExternal(url));
ipcMain.handle('open:folder', (_e, which) => shell.openPath(which === 'du_an' ? path.join(ROOT, 'du_an') : ROOT));

ipcMain.on('log:ui', (_e, m) => logf('UI', m));

ipcMain.handle('ngach:get', () => {
  try { return JSON.parse(fs.readFileSync(path.join(__dirname, 'ngach.json'), 'utf-8')); } catch (e) { logf('ngach.json loi', e); return []; }
});
ipcMain.handle('clip:write', (_e, t) => { clipboard.writeText(String(t)); return true; });
