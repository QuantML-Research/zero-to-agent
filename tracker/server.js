// 零依赖 Node 静态服务器
// 用法：node server.js [--port 7100]  或  npm run dev -- --port 7100
const http = require('http');
const fs = require('fs');
const path = require('path');

function parsePort(argv) {
  const idx = argv.indexOf('--port');
  if (idx !== -1 && argv[idx + 1]) {
    const p = parseInt(argv[idx + 1], 10);
    if (!Number.isNaN(p) && p > 0 && p < 65536) return p;
  }
  // 兼容 --port=7100 形式
  const eq = argv.find((a) => a.startsWith('--port='));
  if (eq) {
    const p = parseInt(eq.split('=')[1], 10);
    if (!Number.isNaN(p) && p > 0 && p < 65536) return p;
  }
  return 7100;
}

const PORT = parsePort(process.argv.slice(2));
const ROOT = __dirname;

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.webp': 'image/webp',
  '.txt': 'text/plain; charset=utf-8',
  '.md': 'text/markdown; charset=utf-8',
  '.pdf': 'application/pdf',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
};

const server = http.createServer((req, res) => {
  let urlPath = decodeURIComponent(req.url.split('?')[0]);
  if (urlPath === '/') urlPath = '/index.html';

  // 防目录穿越：归一化后必须仍位于 ROOT 之内
  const filePath = path.normalize(path.join(ROOT, urlPath));
  if (!filePath.startsWith(ROOT)) {
    res.writeHead(403, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('403 Forbidden');
    return;
  }

  fs.readFile(filePath, (err, data) => {
    if (err) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('404 Not Found');
      return;
    }
    const ext = path.extname(filePath).toLowerCase();
    res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
    res.end(data);
  });
});

server.listen(PORT, () => {
  console.log(`Agent 学习仪表盘已启动: http://localhost:${PORT}/`);
  console.log('按 Ctrl+C 停止服务器');
});
