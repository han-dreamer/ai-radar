// Inline stroke icons, intentionally shared by navigation, panels and feeds.
const shapes = {
  home: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  agent: 'M10 4Q11 12 19 13Q11 14 10 22Q9 14 1 13Q9 12 10 4Z M19 1v7m-3.5-3.5h7',
  saved: 'M6 3h12q1 0 1 1v17l-7-5-7 5V4q0-1 1-1Z',
  jobs: 'M3 6a9 3.5 0 1 0 18 0a9 3.5 0 1 0-18 0m0 0v12a9 3.5 0 0 0 18 0V6M3 12a9 3.5 0 0 0 18 0',
  refresh: 'M21 10a9 9 0 0 0-15-5L3 8m0-6v6h6M3 14a9 9 0 0 0 15 5l3-3m0 6v-6h-6',
  pulse: 'M2 12h5l3-9 4 18 3-9h5',
  flame: 'M13 2Q15 8 10 12Q8 10 8 8Q3 12 5 17a8 8 0 0 0 15-4Q19 6 13 2Z M12 21Q8 20 12 14Q17 20 12 21Z',
  right: 'm9 5 7 7-7 7',
  down: 'm5 9 7 7 7-7',
  up: 'M12 20V4M5 11l7-7 7 7',
  search: 'M17 10a7 7 0 1 1-14 0a7 7 0 0 1 14 0m-2 5 6 6',
  export: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  open: 'M6 18 18 6M6 6h12v12',
  sort: 'M6 20V4L2 8m16-4v16l4-4M6 4l4 4m8 12-4-4',
  paper: 'M5 2h9l5 5v15H5z M14 2v6h5M9 12h6m-6 4h4',
  repo: 'M8 21v-3c-4 1-4-2-6-2m14 5v-4q0-2-1-2c4-.6 6-2 6-6 0-2-1-3-2-4l-.1-3-4 1.8a11 11 0 0 0-6 0L5 2v3Q3 7 3 9c0 4 2 5.5 6 6q-1 1-1 3',
  model: 'm12 2 9 5v10l-9 5-9-5V7z M3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5',
  news: 'M4 19V4h14v14a2 2 0 0 0 4 0V8m-2 12H5a3 3 0 0 1-3-3V9 M8 8h6m-6 4h6m-6 4h3',
  star: 'm12 2 3 6.5 7 1-5 5 1 7-6-3.4-6 3.4 1-7-5-5 7-1z',
  heart: 'M12 21 4 13C-3 6 7-1 12 6 17-1 27 6 20 13Z',
  close: 'M5 5l14 14M5 19 19 5',
  arrow: 'M3 12h18m-7-7 7 7-7 7',
  calendar: 'M4 5h16v16H4z M8 3v4m8-4v4M4 10h16',
  check: 'm4 12 5 5L20 6',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
  help: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.4',
  layers: 'm2 7 10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
};
export const icon = (name, size = 18) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${shapes[name]}"/></svg>`;
export const $ = (s) => document.querySelector(s);
export const esc = (s) =>
  String(s ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
export const names = { paper: '论文', repo: '开源项目', model: '模型', news: '动态' };
export const source = { paper: 'Daily Papers', repo: 'GitHub', model: 'Hugging Face', news: 'OpenAI' };
export const types = Object.keys(names);
export const num = (n) => n.toLocaleString('en-US');
export const datetime = (s) =>
  new Date(s).toLocaleString('zh-CN', {
    hour12: false,
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
export const button = (action, body, cl = '', value = '', title = '') =>
  `<button class="${cl}" data-action="${action}" data-value="${esc(value)}" ${title ? `title="${esc(title)}" aria-label="${esc(title)}"` : ''}>${body}</button>`;
export const metric = (r) =>
  r.source === 'news'
    ? ''
    : icon({ paper: 'up', model: 'heart', repo: 'star' }[r.source], 15) + num(r.metric);
export const mkTitle = (title, right = '') =>
  `<div class="page-title"><h1>${title}</h1><div class="actions">${right}</div></div>`;

export function download(name, content, mime = 'text/markdown') {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([content], { type: mime + ';charset=utf-8' }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

export async function api(path, body, method = 'POST') {
  const r = await fetch(
    '/api/' + path,
    body === undefined
      ? {}
      : { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
  );
  if (!r.ok) {
    const data = await r.json();
    throw Error(typeof data.detail === 'string' ? data.detail : '请求失败，请检查输入');
  }
  return r.json();
}

let timer;
export function toast(text) {
  const el = $('#toast');
  el.textContent = text;
  el.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (el.hidden = true), 3500);
}
export function modal(body) {
  const el = $('#modal');
  el.onclose = () => {
    if (!el.open) el.replaceChildren();
  };
  el.innerHTML = button('close', icon('close'), 'square dismiss', '', '关闭') + body;
  el.showModal();
}
export function dates(end, n) {
  return Array.from({ length: n }, (_, i) =>
    new Date(Date.parse(end) - (n - 1 - i) * 86400000).toISOString().slice(0, 10),
  );
}

// Monotone cubic interpolation between observations. No overshoot between data points.
function curve(points) {
  const slopes = points.slice(1).map(([x, y], i) => (y - points[i][1]) / (x - points[i][0]));
  function m(i) {
    if (i === 0) return slopes[0];
    if (i === slopes.length) return slopes[i - 1];
    const a = slopes[i - 1],
      b = slopes[i];
    return a * b <= 0 ? 0 : (2 * a * b) / (a + b);
  }
  return points.reduce((p, [x, y], i) => {
    if (!i) return `M${x} ${y}`;
    const [a, b] = points[i - 1],
      dx = (x - a) / 3;
    return p + ` C${a + dx} ${b + m(i - 1) * dx},${x - dx} ${y - m(i) * dx},${x} ${y}`;
  }, '');
}

export function spark(values, color, id) {
  const max = Math.max(2, ...values),
    d = curve(values.map((v, i) => [(i * 104) / (values.length - 1), 28 - (v * 24) / max]));
  return `<svg viewBox="0 0 104 30" width="104" height="30" aria-hidden="true">
 <defs><linearGradient id="s${id}" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".24"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs>
 <path d="${d} V30H0Z" fill="url(#s${id})"/><path d="${d}" fill="none" stroke="${color}" stroke-linecap="round" stroke-width="1.6"/></svg>`;
}

export function chart(el, days, rows) {
  const width = el.clientWidth,
    height = el.clientHeight;
  if (!width) return;
  const values = days.map((d) => rows.filter((r) => r.day === d).length);
  const step = Math.max(
    1,
    Math.ceil(Math.max(...values) / 4 / (Math.max(...values) > 30 ? 5 : 1)) *
      (Math.max(...values) > 30 ? 5 : 1),
  );
  const x = (i) => 30 + ((width - 47) * i) / (days.length - 1),
    y = (v) => height - 26 - (v * (height - 38)) / (step * 4);
  const pts = values.map((v, i) => [x(i), y(v)]),
    d = curve(pts);
  const end = days.length - 1,
    tick = width < 510 ? 4 : 7;
  const indices = new Set(Array.from({ length: tick }, (_, i) => Math.round((i * end) / (tick - 1))));
  el.innerHTML = `<svg width="100%" height="100%" role="img" aria-label="每日条目数量，${values.join('、')}">
 <defs><linearGradient id="wash" x2="0" y2="1"><stop stop-color="var(--green)" stop-opacity=".27"/><stop offset="1" stop-color="var(--green)" stop-opacity=".01"/></linearGradient></defs>
 ${[0, 1, 2, 3, 4].map((i) => `<text x="0" y="${y(i * step) + 4}">${i * step}</text><path d="M30 ${y(i * step)}H${width - 17}" stroke="#313739" stroke-dasharray="3 4"/>`).join('')}
 <path d="${d} V${y(0)} H30Z" fill="url(#wash)"/>
 <path d="${d}" stroke="var(--green)" stroke-width="2.5" stroke-linejoin="round" fill="none"/>
 ${pts.map(([cx, cy], i) => `<circle cx="${cx}" cy="${cy}" r="${i === end ? 4 : 2.4}" fill="var(--green)" stroke="#12221e" stroke-width="1.1"/>${indices.has(i) ? `<text x="${cx}" y="${height - 3}" text-anchor="middle">${days[i].slice(5).replace('-', '/')}</text>` : ''}`).join('')}
 </svg>${days.map((day, i) => `<button data-action="day" data-value="${day}" style="left:${x(i)}px;width:${Math.min(38, (width - 47) / end)}px" aria-label="${day}，${values[i]} 条"><span style="${i < 2 ? 'left:50%' : i > end - 2 ? 'right:50%' : 'transform:translateX(-50%)'}">${day.slice(5)}　${values[i]} 条</span></button>`).join('')}`;
}
