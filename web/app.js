import {
  $,
  esc,
  icon,
  names,
  source,
  types,
  num,
  datetime,
  button as b,
  metric,
  mkTitle,
  download,
  api,
  toast,
  modal,
  dates,
  spark,
  chart,
} from './ui.js';
import { weekAction, loadWeeks } from './weeks.js';
import { compareAction } from './compare.js';
import { researchPage, agentAction } from './research.js';

let scope = 'fixed';
const scopeNames = {
  fixed: '固定样本',
  library: '综合资料库',
  legacy: '升级前数据',
  backfill: '历史回溯',
};
const runNames = { routine: '常规', research: '研究补采', legacy: '旧库未知', backfill: '历史回溯' };
function freshness(s) {
  const stamp = info.freshness[s],
    late = !stamp || Date.now() - Date.parse(stamp) > 36 * 3600000;
  const days = new Set(data.items.filter((r) => r.source === s).map((r) => r.day)).size;
  return `<small class="fresh ${late ? 'late' : ''}">最近成功 · ${stamp ? datetime(stamp) : '尚无常规采集'}${late ? ' · 请刷新' : ''}<br>${scopeNames[scope]} · 近 30 天有 ${days} 天记录</small>`;
}
function scopeSwitch() {
  return `<label class="scope">样本<select id="scope" aria-label="统计样本">${Object.entries(scopeNames)
    .map(([k, v]) => `<option value="${k}" ${scope === k ? 'selected' : ''}>${v}</option>`)
    .join('')}</select></label>`;
}
const pages = { home: '情报总览', agent: 'Agent 研究', saved: '我的收藏', jobs: '采集管理' };
const colors = ['#63efbb', '#a799ff', '#69baff', '#ffb66f', '#fa8ba7'];
let info,
  data,
  items,
  view,
  chartRows,
  period = 14,
  kind = '',
  topic = '',
  day = '',
  query = '',
  order = 'score',
  limit = 15,
  series = '',
  timer;
const current = () => (Object.hasOwn(pages, location.hash.slice(1)) ? location.hash.slice(1) : 'home');
const selected = () => dates(info.today, period);
const visible = () => (view === 'saved' ? data.saved : items);
const record = (id) => data.items.find((r) => r.id === id) || data.saved.find((r) => r.id === id);
const tags = (r) =>
  r.tags
    .slice(0, 3)
    .map((t) => b('tag', esc(t), 'tag', t))
    .join('');
const saveBtn = (r) =>
  b(
    'save',
    icon('saved', 18),
    'square bookmark ' + (r.saved ? 'on' : ''),
    r.id,
    r.saved ? '取消收藏' : '加入收藏',
  );
const range = () =>
  `<div class="range">${[7, 14, 30].map((n) => b('range', n + ' 天', period === n ? 'active' : '', n)).join('')}</div>`;
const jump = () => b('research', icon('agent', 17) + '发起研究', 'btn primary');
const watching = (t) => Object.hasOwn(data.watches, t);
const unread = (t) => data.items.filter((r) => r.tags.includes(t) && r.serial > data.watches[t]).length;
const follow = (t) =>
  b('watch', watching(t) ? '已追踪' : '＋ 追踪', watching(t) ? 'link green' : 'link', t);
function following() {
  const keys = Object.keys(data.watches);
  return `<div class="panel watching"><div class="panel-title"><h2>${icon('pulse')}追踪主题</h2>${b('topics', '管理主题' + icon('right', 14), 'link')}</div>
 ${keys.length ? keys.map((t) => `<div class="watch-row">${b('read', esc(t) + ' · ' + unread(t) + ' 条新收录' + icon('right', 14), '', t)}${b('watch', '取消追踪', 'link', t)}</div>`).join('') : '<p class="muted">在热门主题中添加追踪，下次采集后可在这里查看近 30 天内的新收录数量。</p>'}</div>`;
}
function allTopics() {
  const topicRows = trending().map(
    ([t, vals]) =>
      `<div class="watch-row">${b('tag', esc(t) + ' · ' + vals.length + ' 条' + icon('right', 14), '', t)}${follow(t)}</div>`,
  );
  modal(
    `<h2>近 ${period} 天的主题</h2><p class="muted">追踪后，在「我的收藏」查看新收录的内容。</p>${topicRows.join('') || empty('这个时间范围没有主题')}`,
  );
}
function rising() {
  const rows = data.weekly.filter((x) => x.delta > 0);
  return modal(
    `<h2>本周升温主题</h2><p class="muted">比较最近两个完整的 7 天窗口（UTC，不含今天），按主题占比增加的百分点排序。点击主题查看最近 14 天的情报。</p>${rows.map((r) => `<div class="watch-row">${b('rise', `<strong>${r.topic}</strong><small>${r.before}/${r.previous} → ${r.current}/${r.size}</small><em>+${r.delta.toFixed(2)}</em>`, 'rise', r.topic)}${follow(r.topic)}</div>`).join('') || empty('暂未发现升温主题', '每周至少需 4 个有记录的日期和 20 条记录，本周主题至少出现 5 次')}<p class="muted">此处仅反映本地样本，补采和不同来源的覆盖变化会影响结果。</p>`,
  );
}
const empty = (title, desc = '') => `<div class="empty">${title}<small>${desc}</small></div>`;

function trending() {
  const bag = new Map();
  for (const r of items)
    for (const t of r.tags) {
      if (!bag.has(t)) bag.set(t, []);
      bag.get(t).push(r.day);
    }
  return [...bag].sort((a, b) => b[1].length - a[1].length);
}
function topicList(all) {
  return (
    trending()
      .slice(0, all ? 99 : 5)
      .map(([tag, values], i) =>
        b(
          'tag',
          `<span class="rank">${String(i + 1).padStart(2, '0')}</span><strong>${esc(tag)}</strong>${spark(
            selected().map((d) => values.filter((x) => x === d).length),
            colors[i % 5],
            (all ? 'd' : 'h') + i,
          )}<span class="topic-num">${values.length}</span>`,
          'topic',
          tag,
        ),
      )
      .join('') || empty('等待主题数据')
  );
}
function dashboard() {
  return (
    mkTitle('情报总览', scopeSwitch() + range() + jump()) +
    (!items.length && scope === 'fixed'
      ? '<div class="notice">暂无常规采集结果。可刷新采集，或切换至综合资料库查看历史内容。</div>'
      : '') +
    panels()
  );
}
function panels() {
  return `<section class="columns">
 <article class="panel graph">
  <div class="panel-title"><h2>${icon('pulse')}情报趋势</h2>
  ${b('method', icon('help', 16) + ' 统计口径', 'link')}</div>
  <div class="totals">
   ${['', ...types].map((s) => b('series', `<span>${s ? `<i class="dot ${s}"></i>` : ''}${names[s] || '情报总量'}</span><strong>${num(s ? items.filter((r) => r.source === s).length : items.length)}</strong>`, series === s ? 'chosen' : '', s)).join('')}
  </div>
  <div id="graph"></div>
 </article>
 <article class="panel topics"><div class="panel-title"><h2>${icon('flame')}热门主题</h2>
 <div class="actions">${b('rising', icon('pulse', 15) + '本周升温', 'link green')}${b('topics', '全部' + icon('right', 14), 'link')}</div></div>
 <div class="topic-list">${topicList(false)}</div></article>
 </section>`;
}
function panel() {
  return `<section id="feed"><div class="feedbar">
 <h2>${view === 'home' ? '情报流' : '收藏记录'}</h2>
 <div class="tabs">${['', ...types].map((s) => b('filter', esc(names[s] || '全部'), kind === s ? 'active' : '', s)).join('')}</div>
 <div class="tools">
 <label class="search">${icon('search', 17)}<input placeholder="搜索情报…" id="search" type="search" maxlength="100" value="${esc(query)}" aria-label="搜索情报"><kbd>/</kbd></label>
 <label class="sort">${icon('sort', 16)}<select id="sort" aria-label="排序"><option value="score">综合热度</option><option value="day" ${order === 'day' ? 'selected' : ''}>时间最新</option></select>${icon('down', 13)}</label>
 ${b('csv', icon('export', 17), 'square outline', '', '导出筛选结果 CSV')}</div></div>
 <div id="filters"></div><div class="panel rows" id="rows"></div></section>`;
}
function filtered() {
  const needle = query.toLowerCase().trim();
  return visible()
    .filter(
      (r) =>
        (!kind || r.source === kind) &&
        (!topic || r.tags.includes(topic)) &&
        (!day || day === r.day) &&
        (!needle ||
          [r.title, r.tags.join(' '), r.summary, r.extra, source[r.source]]
            .join(' ')
            .toLowerCase()
            .includes(needle)),
    )
    .sort(
      (a, c) =>
        (order === 'day' ? c.day.localeCompare(a.day) : 0) ||
        c.score - a.score ||
        c.day.localeCompare(a.day),
    );
}
function feedRows() {
  const list = filtered();
  $('#filters').innerHTML =
    topic || day || query || kind
      ? `<div class="filters">${list.length} 条结果 ${esc(topic || day)} ${topic ? follow(topic) + b('research', icon('agent', 14) + ' 研究', 'link', topic) : ''}${b('reset', '清除筛选' + icon('close', 13), 'link')}</div>`
      : '';
  $('#rows').innerHTML =
    list
      .slice(0, limit)
      .map(
        (r) => `<article class="row">
 <span class="source ${r.source}">${icon(r.source, 21)}</span>
 <div class="rowbody">
 ${b('detail', esc(r.title), 'headline', r.id)}
 <div class="meta"><span>${source[r.source]}</span><i></i>${r.day.slice(5).replace('-', '/')}${tags(r)}</div>
 </div>
 <div class="metric">${metric(r)}</div>${saveBtn(r)}
 ${info.demo ? '' : `<a class="square" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer" title="查看原文" aria-label="查看原文">${icon('open', 19)}</a>`}
 </article>`,
      )
      .join('') + (list.length > limit ? b('more', '加载更多' + icon('down', 15), 'load') : '') ||
    (info.running
      ? empty('正在采集公开数据…', '结果将自动显示在这里')
      : !data.items.length && view === 'home'
        ? empty('尚未采集到数据', '可在采集管理中查看日志并重试，或使用 --demo 离线运行')
        : view === 'saved' && !data.saved.length
          ? empty('还没有收藏', '点击情报旁的书签图标即可收藏')
          : empty('没有匹配的情报', '试试其他关键词或更大的时间范围'));
}
function showFeed() {
  const feed = $('#feed');
  if (!feed) return;
  feed.outerHTML = panel();
  feedRows();
}
function draw() {
  const el = $('#graph');
  if (!el) return;
  chartRows = series ? items.filter((r) => r.source === series) : items;
  chart(el, selected(), chartRows);
}
const observer = new ResizeObserver(draw);
function detail(r) {
  if (!r) return toast('记录已不在当前时间范围');
  const pid = r.source === 'paper' && r.url.match(/\/papers\/(\d{4}\.\d{4,5})$/)?.[1];
  const links = [];
  if (pid && !info.demo) {
    links.push(
      `<a class="link green" href="https://arxiv.org/abs/${pid}" target="_blank" rel="noopener noreferrer">arXiv 论文 ${icon('open', 14)}</a>`,
    );
    if (/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/?$/.test(r.extra))
      links.push(
        `<a class="link green" href="${esc(r.extra)}" target="_blank" rel="noopener noreferrer">代码仓库 ${icon('open', 14)}</a>`,
      );
  }
  modal(`<div class="meta">${icon(r.source)} ${source[r.source]} <i></i> ${r.day}</div>
 <h2>${esc(r.title)}</h2>
 <div class="meta">${tags(r)}</div>
 <p>${esc(r.summary) || '来源未提供摘要'}</p>
 ${links.length ? links.join('　') : r.extra ? `<p class="muted">${esc(r.extra)}</p>` : ''}
 <div class="detail-stats">综合热度 ${r.score}　${metric(r)}</div><small id="observations"></small>
 ${r.repository ? b('compare', icon('repo', 16) + ' 复现条件', 'btn', r.id) : ''}<small class="fresh" id="origins"></small><footer>${saveBtn(r)}${b('research', icon('agent') + '研究相关主题', 'btn', r.tags[0] || r.title.slice(0, 60))}
 ${info.demo ? '' : `<a class="btn primary" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">查看原文 ${icon('open', 16)}</a>`}</footer>`);
  const origins = $('#origins');
  api('origins/' + r.id)
    .then((rows) => {
      if (origins)
        origins.textContent =
          '发现记录 · ' +
          rows
            .slice(0, 4)
            .map(
              (x) => runNames[x.kind] + ' ' + datetime(x.observed) + (x.run_id ? ' #' + x.run_id : ''),
            )
            .join(' / ');
    })
    .catch((e) => toast(e.message));
  if (r.source !== 'news')
    api('history/' + r.id)
      .then((rows) => {
        if ($('#observations'))
          $('#observations').textContent =
            rows.length > 1
              ? `实采记录 · ${rows[0].day} 至 ${rows.at(-1).day}，指标从 ${rows[0].metric} 变为 ${rows.at(-1).metric}`
              : '仅有一天的观测记录，尚无跨日变化';
      })
      .catch((e) => toast(e.message));
}
function jobs() {
  const status = { ok: '完成', error: '失败', partial: '部分成功' };
  return (
    mkTitle(
      '采集管理',
      info.demo
        ? ''
        : b('backfill', icon('calendar') + '回溯论文 30 天', 'btn') +
            b('sync', icon('refresh', 16) + '采集全部', 'btn primary'),
    ) +
    `<div class="sources">${types
      .map((s) => {
        const last = info.runs.find((r) => r.source === s);
        return `<article class="panel"><span class="source ${s}">${icon(s, 22)}</span><h3>${source[s]}</h3>
 <p>${{ paper: 'HTML · 每日论文榜单', repo: 'REST · 近月新建仓库', model: 'REST · 热门模型', news: 'RSS · 官方动态' }[s]}</p>
 <small>${last ? `${datetime(last.started)} · ${status[last.status]}` : '尚未执行'}</small>${freshness(s)}
 ${info.demo ? '' : b('sync', info.current === s ? '采集中…' : '立即采集' + icon('arrow', 16), 'link green', s)}</article>`;
      })
      .join('')}</div>
 <article class="panel logs"><div class="panel-title"><h2>采集日志</h2>${b('method', icon('help', 15) + ' 统计口径', 'link')}</div>
 <div class="table-wrap"><table><thead><tr>${['本地时间', '数据源', '状态', '读取', '新增', '丢弃', '耗时', '说明'].map((t) => `<th>${t}</th>`).join('')}</tr></thead><tbody>
 ${info.runs.map((r) => `<tr><td>${datetime(r.started)}</td><td>${source[r.source]}</td><td class="${r.status}">${status[r.status]}</td><td>${r.fetched}</td><td>${r.added}</td><td>${r.rejected}</td><td>${r.elapsed}s</td><td>${runNames[r.kind]} · ${esc(r.detail)}</td></tr>`).join('')}</tbody></table></div>${info.runs.length ? '' : empty('暂无采集记录')}
 </article>`
  );
}

function render() {
  view = current();
  observer.disconnect();
  $('nav').innerHTML = Object.entries(pages)
    .map(
      ([k, label]) => `<a href="#${k}" class="${view === k ? 'active' : ''}">${icon(k, 17)}${label}</a>`,
    )
    .join('');
  items = data.items.filter((r) => r.day >= selected()[0]);
  document.title = pages[view] + ' · AI Radar';
  $('#main').innerHTML =
    (info.demo ? '<div class="notice">离线演示 · 全部为模拟数据，已关闭联网和外部模型</div>' : '') +
    (view === 'home'
      ? dashboard() + panel()
      : view === 'saved'
        ? mkTitle('我的收藏', jump()) +
          '<section id="weeks" class="panel watching"></section>' +
          following() +
          panel()
        : view === 'jobs'
          ? jobs()
          : researchPage(info, period));
  if ($('#weeks')) loadWeeks().catch((e) => toast(e.message));
  if ($('#graph')) observer.observe($('#graph'));
  if ($('#rows')) feedRows();
}
function reset() {
  query = kind = topic = day = series = '';
  limit = 15;
}
function filterBy(type, value) {
  reset();
  if (type === 'tag') topic = value;
  else day = value;
  if (current() !== 'home') location.hash = 'home';
  else {
    showFeed();
    draw();
    document.querySelectorAll('.totals button').forEach((el, i) => el.classList.toggle('chosen', !i));
  }
  requestAnimationFrame(() => $('#feed')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
}
function exportCsv() {
  const rows = filtered();
  if (!rows.length) return toast('没有可导出的记录');
  const cell = (v) => {
    let s = String(v ?? '');
    if (/^[\s]*[=+@-]/.test(s)) s = "'" + s;
    return '"' + s.replaceAll('"', '""') + '"';
  };
  const records = [
    ['来源', '日期 UTC', '标题', '摘要', '主题', '指标', '热度', '链接', '首次采集 UTC'],
    ...rows.map((r) => [
      source[r.source],
      r.day,
      r.title,
      r.summary,
      r.tags.join(' '),
      r.metric,
      r.score,
      info.demo ? '' : r.url,
      r.first_seen,
    ]),
  ];
  download(
    `AI-Radar-${info.demo ? 'demo-' : ''}${info.today}.csv`,
    '\ufeff' + records.map((row) => row.map(cell).join(',')).join('\r\n'),
    'text/csv',
  );
}
function statusBar() {
  const latest = info.runs.find((r) => r.status !== 'error');
  $('#state').innerHTML =
    `<i></i>${info.demo ? '离线演示' : info.running ? '采集中 · ' + (source[info.current] || '准备中') : latest ? '最近采集 ' + datetime(latest.started) : '等待采集'}`;
  $('#refresh').innerHTML = icon('refresh', 16) + (info.running ? '采集中' : '刷新采集');
  $('#refresh').disabled = info.running || info.demo;
  $('#refresh').classList.toggle('busy', info.running);
}
async function update(force = false) {
  clearTimeout(timer);
  const before = info;
  info = await api('status');
  statusBar();
  const changed =
    !before ||
    force ||
    before.running !== info.running ||
    before.runs[0]?.id !== info.runs[0]?.id ||
    info.today !== before.today;
  if (changed) {
    data = await api('feed?scope=' + scope);
    if (!before || (current() !== 'agent' && document.activeElement?.id !== 'search')) render();
    else if (document.activeElement?.id === 'search') {
      items = data.items.filter((r) => r.day >= selected()[0]);
      feedRows();
      if (current() === 'home' && $('#graph')) {
        observer.disconnect();
        $('.columns').outerHTML = panels();
        observer.observe($('#graph'));
      }
    }
  }
  if (before?.running && !info.running)
    toast(
      info.runs.slice(0, 4).some((x) => x.status !== 'ok') ? '采集结束，部分来源请查看日志' : '采集完成',
    );
  timer = setTimeout(() => update().catch(retry), info.running ? 1700 : 30000);
}
function retry(e) {
  toast('无法获取数据 · ' + e.message);
  timer = setTimeout(() => update(true).catch(retry), 5000);
}
async function sync(s = 'all', pages = 2) {
  if (info.demo) return toast('离线演示模式不支持采集');
  if (info.running) return toast('已有采集任务正在运行');
  await api('collect', { source: s || 'all', pages });
  toast('已提交任务，一分钟内的相同请求将使用缓存');
  await update(true);
}
async function action(a, v) {
  if (['compare', 'verify', 'exportCompare'].includes(a)) return compareAction(a, v, info.demo);
  if (a === 'close') return $('#modal').close();
  if (a === 'research') {
    $('#modal').close();
    sessionStorage.setItem('draft', v);
    location.hash = 'agent';
    return;
  }
  if (a === 'range') {
    period = Number(v);
    limit = 15;
    day = '';
    render();
    return;
  }
  if (a === 'series') {
    series = v;
    document
      .querySelectorAll('.totals button')
      .forEach((el) => el.classList.toggle('chosen', el.dataset.value === v));
    draw();
    return;
  }
  if (a === 'topics') return allTopics();
  if (a === 'rising') return rising();
  if (a === 'rise') {
    $('#modal').close();
    period = 14;
    render();
    return filterBy('tag', v);
  }
  if (a === 'watch' || a === 'read') {
    const enable = a === 'read' || !watching(v);
    data.watches = await api('watch/' + encodeURIComponent(v), { saved: enable }, 'PUT');
    if (a === 'read') {
      period = 30;
      return filterBy('tag', v);
    }
    const isRising = $('#modal').open && $('#modal h2')?.textContent === '本周升温主题';
    render();
    if ($('#modal').open) {
      if (isRising) rising();
      else allTopics();
    }
    toast(enable ? '已追踪，在我的收藏查看更新' : '已取消追踪');
    return;
  }
  if (a === 'tag' || a === 'day') {
    const active = series;
    $('#modal').close();
    filterBy(a, v);
    if (a === 'day') {
      kind = active;
      showFeed();
    }
    return;
  }
  if (a === 'method')
    return modal(
      `<h2>统计口径</h2><p>固定样本只统计常规采集，综合资料库还包括历史回溯及升级前记录。研究补采仅用于对应研究。趋势按 UTC 日期统计去重条目。论文按 Daily Papers 上榜日，项目和模型按创建日，动态按发布日期。点击数量可切换曲线，点击日期可筛选。</p><p>图中 0 表示本地没有该日记录，可能是未采集、未更新或采集失败。热门主题按匹配的条目数排列，一条内容可有多个主题。</p><p>热度综合时效性和来源内的互动量，约每 10 天衰减一半。论文用赞同数，项目用 Star，模型用喜欢数，新闻使用固定基准。只反映当前样本的相对排序。</p><a class="link green" data-action="close" href="#jobs">查看采集日志 →</a>`,
    );
  if (a === 'filter') {
    kind = v;
    limit = 15;
    showFeed();
    return;
  }
  if (a === 'reset') {
    reset();
    render();
    return;
  }
  if (a === 'more') {
    limit += 20;
    feedRows();
    return;
  }
  if (a === 'detail') return detail(record(v));
  if (a === 'save') {
    const row = record(v),
      next = !row.saved;
    await api('saved/' + v, { saved: next }, 'PUT');
    row.saved = next;
    data.saved = data.saved.filter((r) => r.id !== v);
    if (next) data.saved.unshift(row);
    if ($('#rows')) feedRows();
    const modalBtn = $('#modal .bookmark');
    if (modalBtn) modalBtn.outerHTML = saveBtn(row);
    toast(next ? '已加入收藏' : '已取消收藏');
    return;
  }
  if (a === 'csv') return exportCsv();
  if (a === 'sync') return sync(v);
  if (a === 'backfill') return sync('paper', 22);
  if (a.startsWith('week-')) return weekAction(a, v, info.demo);
  return agentAction(a, v, () => update(true));
}
document.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-action]');
  if (btn) action(btn.dataset.action, btn.dataset.value).catch((e) => toast(e.message));
});
$('#refresh').onclick = () => sync().catch((e) => toast(e.message));
document.addEventListener('input', (e) => {
  if (e.target.id === 'search') {
    query = e.target.value;
    limit = 15;
    feedRows();
  }
});
document.addEventListener('change', (e) => {
  if (e.target.id === 'scope') {
    scope = e.target.value;
    reset();
    update(true).catch(retry);
    return;
  }
  if (e.target.id === 'sort') {
    order = e.target.value;
    feedRows();
  }
});
document.addEventListener('keydown', (e) => {
  if (e.key === '/' && $('#search') && !$('#modal').open && document.activeElement.id !== 'search') {
    e.preventDefault();
    $('#search').focus();
  }
});
window.onhashchange = () => {
  if (!data) return;
  if (!(topic || day) || current() !== 'home') reset();
  render();
  window.scrollTo(0, 0);
};
update().catch(retry);
