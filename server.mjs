import { createServer } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('.', import.meta.url));
const port = Number(process.env.PORT || 3000);
const types = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8' };
const sendJson = (res, status, value) => {
  res.writeHead(status, { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' });
  res.end(JSON.stringify(value));
};
const normalizeText = value => String(value || '').normalize('NFKC').toLocaleLowerCase('ko-KR').replace(/[\s\p{P}\p{S}]+/gu, '');

const database = JSON.parse(await readFile(join(root, 'data', 'foods.json'), 'utf8'));
for (const row of database) {
  row._name = normalizeText(row[1]);
  row._extra = normalizeText([row[3], row[4], row[10]].join(' '));
}

function iconFor(type, category) {
  if (type === '건강기능식품') return '💊';
  if (/음료|차류|주류/.test(category)) return '🥤';
  if (/밥|죽|면|빵|떡/.test(category)) return '🍚';
  if (/육류|고기|축산/.test(category)) return '🥩';
  if (/수산|어류|해조/.test(category)) return '🐟';
  if (/김치|채소|과일/.test(category)) return '🥬';
  return '🍽️';
}

function searchFoods(query) {
  const q = normalizeText(query);
  const hits = [];
  for (let i = 0; i < database.length; i++) {
    const row = database[i];
    const name = row._name;
    const nameMatch = name.includes(q);
    const extraMatch = !nameMatch && row._extra.includes(q);
    if (!nameMatch && !extraMatch) continue;
    const kindRank = row[2] === '음식' ? 0 : row[2] === '가공식품' ? 1 : 2;
    const nameRank = name === q ? 0 : name.startsWith(q) ? 1 : nameMatch ? 2 : 3;
    hits.push({ row, score: nameRank * 10 + kindRank });
  }
  hits.sort((a, b) => a.score - b.score || String(a.row[1]).localeCompare(String(b.row[1]), 'ko'));
  return hits.slice(0, 30).map(({ row }) => ({
    id: row[0], name: row[1], type: row[2], category: row[3], representative: row[4], serving: row[5],
    kcal: row[6], carb: row[7], protein: row[8], fat: row[9], manufacturer: row[10], emoji: iconFor(row[2], row[3]),
    source: '식품의약품안전처 DB'
  }));
}

createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  if (req.method === 'GET' && url.pathname === '/api/search') {
    const query = (url.searchParams.get('q') || '').trim();
    if (query.length < 1 || query.length > 40) return sendJson(res, 200, { foods: [] });
    return sendJson(res, 200, { foods: searchFoods(query) });
  }
  if (req.method !== 'GET' && req.method !== 'HEAD') {
    res.writeHead(405, { 'content-type': 'application/json; charset=utf-8' });
    return res.end(JSON.stringify({ error: '지원하지 않는 요청이에요.' }));
  }
  let pathname = decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname);
  pathname = normalize(pathname).replace(/^([/\\])+/, '');
  const file = join(root, pathname);
  if (!file.startsWith(root)) {
    res.writeHead(403);
    return res.end('Forbidden');
  }
  try {
    const info = await stat(file);
    if (!info.isFile()) throw new Error('Not a file');
    res.writeHead(200, { 'content-type': types[extname(file)] || 'application/octet-stream', 'cache-control': 'no-cache' });
    if (req.method === 'HEAD') return res.end();
    res.end(await readFile(file));
  } catch {
    res.writeHead(404, { 'content-type': 'text/plain; charset=utf-8' });
    res.end('Not found');
  }
}).listen(port, () => console.log(`MealScan is ready at http://localhost:${port}`));
