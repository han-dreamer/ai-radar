import { $, api, esc, button as b, icon, modal, names, download } from './ui.js';
import { describe } from './plans.js';

const captions = {
  install: '安装说明',
  hardware: '硬件信息',
  local: '本地运行',
  weights: '权重',
  dataset: '数据集',
  accessible: '首次确认可访问',
};
const coverage = (w) => (w.size ? `${w.matched}/${w.size} · ${w.days} 天` : '缺测');
const delta = (m) =>
  `${names[m.source]} · ${m.title}　${m.first} 至 ${m.last}　${m.before} → ${m.after} (${m.delta > 0 ? '+' : ''}${m.delta})`;
const notice = (r) =>
  `${r.slug} · ${r.checked.slice(0, 10)} · ${r.keys.map((k) => captions[k]).join('、')}`;
let report;

export async function loadWeeks() {
  const el = $('#weeks');
  if (!el) return;
  const subs = await api('subscriptions');
  el.innerHTML = `<div class="panel-title"><h2>${icon('calendar')}条件周报</h2>${b('research', '新建研究 ' + icon('arrow', 15), 'link green')}</div>
 <p class="muted">按固定样本统计上个完整自然周（UTC）。手动生成或在定时采集后归档，同一周只保存一份。</p>
 ${
   subs.length
     ? subs
         .map(
           (s) => `<div class="watch-row week-row"><div><strong>${esc(s.title)}</strong>
 <small class="plan-text">${esc(describe({ ...s.plan, days: 7 }))}</small>
 <div class="chips">${s.dates.map((d) => b('week-open', '截至 ' + d, 'link', s.id + '|' + d)).join('')}</div></div>
 <div class="actions">${s.active ? b('week-open', '查看周报', 'btn', s.id) : ''}${b('week-toggle', s.active ? '暂停' : '恢复', 'link', s.id + '|' + (s.active ? '0' : '1'))}</div></div>`,
         )
         .join('')
     : '<p class="muted">在 Agent 报告中选择「订阅此条件的周报」，即可跟踪对应内容。</p>'
 }`;
}
function notes(r) {
  return [
    '内容按事件日计，首次收录和指标变化按采集日计。分母是该来源同期的固定样本量。天数表示有记录的事件日期。缺测表示没有同期固定样本，不能区分停采和来源无发布。',
    `本周命中 ${r.total} 条 · 截至周末的近 30 天样本中本周首次常规收录 ${r.discovered} 条`,
    ...r.groups.map(
      (g) => `${names[g.source]}　上期 ${coverage(g.previous)}　→　本期 ${coverage(g.current)}`,
    ),
    '同一周内的指标观测（仅常规采集）',
    ...(r.changes.length ? r.changes.map(delta) : ['观测不足，缺少同一条目的两个不同观测日。']),
    '仓库及文档更新',
    ...(r.updates.length ? r.updates.map(notice) : ['暂无已核实的新增线索。']),
  ];
}

export async function weekAction(action, value, demo) {
  const [id, end] = value.split('|');
  if (action === 'week-toggle') {
    await api('subscriptions/' + id, { saved: end === '1' }, 'PUT');
    return loadWeeks();
  }
  if (action === 'week-md') {
    const safe = (s) => String(s).replace(/([\\<>\x60*_[\]#!|])/g, '\\$1');
    const r = report;
    const lines = [
      '# ' + (demo ? '模拟周报 · ' : '周报 · ') + safe(r.title),
      r.start + ' — ' + r.end + ' UTC',
      safe(describe({ ...r.plan, days: 7 })),
      ...notes(r).map(safe),
      '## 证据',
      ...r.evidence.map(
        (item) => '- ' + safe(item.title) + (demo ? '' : ' <' + encodeURI(item.url) + '>'),
      ),
    ];
    return download('AI-Radar-week-' + r.end + '.md', lines.join('\n\n'));
  }
  const r = await api('digests/' + id + (end ? '?ending=' + encodeURIComponent(end) : ''), {});
  report = r;
  modal(`<small>${demo ? '模拟数据 · ' : ''}${r.start} — ${r.end} UTC</small><h2>${esc(r.title)}</h2>
 ${b('week-md', icon('export', 15) + '导出周报', 'btn')}<small class="plan-text">${esc(describe({ ...r.plan, days: 7 }))}</small>
 ${notes(r)
   .map((s) =>
     s === '同一周内的指标观测（仅常规采集）' || s === '仓库及文档更新'
       ? `<h3>${s}</h3>`
       : `<p class="week-detail">${esc(s)}</p>`,
   )
   .join('')}
 <h3>本周阅读</h3>${r.evidence.map((i) => `<p>${demo ? esc(i.title) : `<a href="${esc(i.url)}" target="_blank" rel="noopener noreferrer">${esc(i.title)} ${icon('open', 14)}</a>`}</p>`).join('') || '<p>这个时间窗口暂无符合条件的固定样本。</p>'}`);
  await loadWeeks();
}
