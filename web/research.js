import { $, api, esc, button as b, icon, source, mkTitle, datetime, download, toast } from './ui.js';

import { preview, readPlan, clearPlan, describe } from './plans.js';
let info,
  result,
  busy = false,
  steps = [];
const examples = [
  '有代码的多模态论文，排除机器人方向',
  '最近有哪些多模态论文？',
  'RAG 检索有哪些进展？',
  '总结最近的技术热点',
];
async function history() {
  const reports = await api('reports');
  if ($('#past'))
    $('#past').innerHTML =
      reports
        .map((r) =>
          b(
            'report',
            `<span>${esc(r.question)}</span><small>${datetime(r.created)}</small>`,
            'past',
            r.id,
          ),
        )
        .join('') || '<p class="muted">你的报告会保存在本机。</p>';
}
function intro() {
  return `<div class="intro"><div class="radar"><div></div><i></i><i></i><i></i></div><h2>今天想研究什么？</h2>
 <p>从本地情报库检索证据，按需补采，生成带来源的研究简报。</p>
 <div class="examples">${examples.map((q) => b('ask', icon('arrow', 16) + q, '', q)).join('')}</div></div>`;
}
function trace() {
  return `<details class="trace" ${busy ? 'open' : ''}><summary>${icon('pulse', 17)} ${busy ? '研究中…' : '工具调用记录'} · ${steps.length} 步 ${icon('down', 14)}</summary>
 ${steps.map((s) => `<p><code>${esc(s.tool)}</code>${esc(s.message)}</p>`).join('')}</details>`;
}
function body() {
  if (!result) return busy ? trace() : intro();
  const r = result;
  const linked = r.evidence.filter((x) => x.repository);
  return `<div class="report"><div class="panel-title"><small>${r.as_of} · ${r.days} 天 · ${r.total} 条匹配</small>${b('md', icon('export', 16) + '导出 Markdown', 'link')}</div>
 <h2>${esc(r.question)}</h2>${r.plan?.days ? `<small class="plan-text">${esc(describe(r.plan))}</small>` : ''}${trace()}
 ${r.synthesis ? `<h3>模型分析 · 请核对引用</h3><p>${esc(r.synthesis)}</p>` : ''}
 ${r.plan?.days ? b('subscribe', icon('calendar', 16) + ' 订阅此条件的周报', 'btn') : ''}
 <h3>样本分析</h3><p>${esc(r.summary)}</p>
 ${r.evidence.length ? '<h3>来源与证据</h3>' : ''}
 ${linked.length ? `<div class="comparebar"><small>选取 1–5 个关联仓库</small>${b('compare', icon('layers', 16) + '对比复现条件', 'btn')}</div>` : ''}
 ${r.evidence
   .map(
     (
       item,
       i,
     ) => `<article class="evidence">${item.repository ? `<label class="candidate-label"><input type="checkbox" class="candidate" value="${item.id}" ${linked.indexOf(item) < 3 ? 'checked' : ''}> ${esc(item.repository)}</label>` : ''}<small>[${i + 1}]　${source[item.source]} · ${item.day}</small>
 <h4>${info.demo ? esc(item.title) : `<a target="_blank" rel="noopener noreferrer" href="${esc(item.url)}">${esc(item.title)} ${icon('open', 15)}</a>`}</h4>
 <p>${esc(item.summary.slice(0, 240))}${item.summary.length > 240 ? '…' : ''}</p></article>`,
   )
   .join('')}</div>`;
}
function repaint() {
  if (!$('#output')) return;
  $('#output').innerHTML = body();
  $('#start').disabled = busy;
  $('#start').innerHTML = busy ? '生成中…' : icon('agent', 16) + '开始研究';
}
export function researchPage(state, period) {
  info = state;
  const draft = sessionStorage.getItem('draft') || '';
  if (draft && !busy) {
    result = null;
    sessionStorage.removeItem('draft');
  }
  history().catch((e) => toast(e.message));
  return (
    mkTitle('Agent 研究', b('new', '＋ 新研究', 'btn')) +
    `<div class="workbench">
 <div><section class="panel composer">
 <textarea id="question" maxlength="260" rows="2" placeholder="输入主题或研究问题，例如 AI Agent、RAG、Qwen…" aria-label="研究问题">${esc(draft)}</textarea>
 <div class="controls">
 <select id="days" aria-label="研究范围">${[7, 14, 30].map((d) => `<option value="${d}" ${d === period ? 'selected' : ''}>近 ${d} 天</option>`).join('')}</select>
 <label title="证据不足时，将检索词发往 GitHub 或 Hugging Face"><input id="online" type="checkbox" ${info.demo ? 'disabled' : ''}>按需联网</label>
 <label title="${info.model ? '将问题和证据摘要发往已配置的模型服务' : '未配置 RADAR_LLM_URL 和 RADAR_LLM_MODEL，当前使用本地策略'}"><input id="model" type="checkbox" ${info.model ? '' : 'disabled'}>模型增强</label>
 ${b('plan', icon('layers', 15) + '检查条件', 'btn')}<button id="start" data-action="start" class="btn primary" ${busy ? 'disabled' : ''}>${busy ? '生成中…' : icon('agent', 16) + '开始研究'}</button></div>
 <form id="planForm"></form></section>
 <section id="output" class="panel">${body()}</section></div>
 <aside class="panel"><h2>${icon('clock', 17)}历史报告</h2><div id="past"></div></aside>
 </div>`
  );
}

function markdown() {
  const safe = (s) => String(s).replace(/([\\<>\x60*_[\]#!|])/g, '\\$1');
  const r = result;
  const lines = [
    '# ' + safe(r.question),
    `${info.demo ? '模拟数据 · ' : ''}AI Radar · ${r.as_of} UTC · 近 ${r.days} 天 · ${r.total} 条匹配`,
  ];
  if (r.plan?.days) lines.push(safe(describe(r.plan)));
  if (r.synthesis) lines.push('## 模型分析（请核对引用）', safe(r.synthesis));
  lines.push('## 样本分析', safe(r.summary), '## 证据');
  r.evidence.forEach((v, i) =>
    lines.push(
      `${i + 1}. ${safe(v.title)} · ${source[v.source]} · ${v.day}${info.demo ? '' : ' <' + encodeURI(v.url) + '>'}`,
    ),
  );
  lines.push('## 工具调用记录', ...r.trace.map((t) => '- ' + safe(t.tool) + ' — ' + safe(t.message)));
  download(`AI-Radar-${r.as_of}-${r.id}.md`, lines.join('\n\n'));
}

export async function agentAction(action, value, refresh) {
  if (busy) return toast('研究任务正在执行');
  if (action === 'plan') return preview(info);
  if (action === 'clearplan') return clearPlan();
  if (action === 'restoreDays') {
    $('#planForm [name="days"]').value = value;
    return;
  }
  if (action === 'ask') {
    clearPlan();
    $('#question').value = value;
    $('#question').focus();
    return;
  }
  if (action === 'new') {
    clearPlan();
    result = null;
    steps = [];
    $('#question').value = '';
    repaint();
    return;
  }
  if (action === 'report') {
    result = await api('reports/' + value);
    steps = result.trace;
    repaint();
    return;
  }
  if (action === 'subscribe') {
    await api('subscriptions', { title: result.question, plan: result.plan });
    toast('条件已保存，可在我的收藏查看周报');
    location.hash = 'saved';
    return;
  }
  if (action === 'md') return markdown();
  if (action !== 'start') return;
  const question = $('#question').value.trim();
  if (!question) return toast('请输入研究问题');
  const req = {
    plan: readPlan(),
    question,
    days: Number($('#days').value),
    online: $('#online').checked,
    model: $('#model').checked,
  };
  result = null;
  steps = [];
  busy = true;
  repaint();
  try {
    const resp = await fetch('/api/research', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req),
    });
    if (!resp.ok) throw Error('研究请求失败，请检查设置');
    const reader = resp.body.pipeThrough(new TextDecoderStream()).getReader();
    let text = '';
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      text += chunk.value;
      const lines = text.split('\n');
      text = lines.pop();
      for (const line of lines.filter(Boolean)) {
        const event = JSON.parse(line);
        if (event.step) steps.push(event.step);
        if (event.result) result = event.result;
        repaint();
      }
    }
    if (!result) throw Error('未收到完整报告，请重试');
    await history();
    if (req.online) await refresh();
  } finally {
    busy = false;
    repaint();
  }
}
