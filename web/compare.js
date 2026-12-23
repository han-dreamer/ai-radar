import { $, api, esc, button as b, icon, modal, toast, download, datetime } from './ui.js';

const states = {
  unlinked: '暂无关联',
  pending: '待核验',
  unknown: '未确认',
  unavailable: '当前不可访问',
  accessible: '公开可访问',
  demo: '模拟仓库',
};
const labels = {
  install: '安装指引',
  hardware: '硬件要求',
  weights: '模型权重',
  dataset: '数据集',
  local: '本地运行',
};
const unknown = '未确认';
let current = [],
  demo = false;
const repoUrl = (r) => 'https://github.com/' + r.slug;
function cell(r) {
  const header = demo
    ? esc(r.slug)
    : `<a class="link green" href="${esc(repoUrl(r))}" target="_blank" rel="noopener noreferrer">${esc(r.slug)}${icon('open', 14)}</a>`;
  return `<article><small>${esc(r.basis)} 提供链接 · ${r.checked ? datetime(r.checked) : '尚未核验'}</small>
 <h3>${header}</h3><p>${esc(r.title)}</p>
 <span class="badge ${r.state === 'accessible' ? 'ok' : ''}">${states[r.state]}${r.cached ? ' · 缓存' : ''}${r.expired ? ' · 已过期' : ''}</span>
 ${r.reason ? `<div class="hint">${esc(r.reason)}</div>` : ''}</article>`;
}
function rows(r) {
  return {
    项目语言: r.language || unknown,
    许可证标识: r.license && r.license !== 'NOASSERTION' ? r.license : unknown,
    仓库状态: r.archived == null ? unknown : r.archived ? '已归档' : '未归档',
    最近推送: r.pushed?.slice(0, 10) || unknown,
    实际运行: '未执行',
  };
}
function signal(r, key) {
  const hit = r.signals[key];
  if (!hit) return `<span class="dim">${unknown}</span>`;
  const link = r.readme?.split('#')[0] + '#L' + hit.line;
  const ref = demo
    ? `模拟行 ${hit.line}`
    : `<a target="_blank" rel="noopener noreferrer" href="${esc(link)}">README · L${hit.line} ${icon('open', 13)}</a>`;
  return `<small class="green">${ref}</small><div>${esc(hit.text)}</div>`;
}
function display() {
  const records = current.filter((r) => r.slug);
  if (!records.length)
    return modal('<h2>没有可核验的仓库</h2><p>该来源未提供格式合规的代码仓库地址。</p>');
  const all = Object.keys(rows(records[0]));
  modal(`<div class="comparison"><h2>复现条件对比</h2>
 <p class="muted">${demo ? '离线模拟 · 所有内容均为示例。' : '仅查看公开元数据与 README 片段。链接由来源提供，关联仍须人工确认。'} 未运行仓库代码，文档提及某项要求不代表已满足。</p>
 <div class="tools">${demo ? '' : b('verify', icon('refresh', 16) + '联网核验', 'btn primary')}${b('exportCompare', icon('export', 16) + '导出对比', 'btn')}</div>
 ${records.length > 1 ? '<small class="swipe">左右滑动表格，查看其他候选项目</small>' : ''}
 <div class="table-wrap" tabindex="0" aria-label="候选项目对比表"><table><thead><tr><th>候选项目</th>${records.map((r) => `<th>${cell(r)}</th>`).join('')}</tr></thead><tbody>
 ${all.map((k) => `<tr><th>${k}</th>${records.map((r) => `<td>${esc(rows(r)[k])}</td>`).join('')}</tr>`).join('')}
 ${Object.entries(labels)
   .map(
     ([key, name]) =>
       `<tr><th>${name}</th>${records.map((r) => `<td>${signal(r, key)}</td>`).join('')}</tr>`,
   )
   .join('')}
 </tbody></table></div></div>`);
}

export async function compareAction(action, value, isDemo) {
  demo = isDemo;
  if (action === 'exportCompare') {
    const safe = (s) => String(s).replace(/([\\<>\x60*_[\]#!|])/g, '\\$1');
    let out = [
      demo ? '# 模拟复现条件对比' : '# 复现条件对比',
      '仅按来源链接和文档核对，未执行仓库代码。',
    ];
    for (const r of current.filter((x) => x.slug)) {
      out.push(
        '## ' + safe(r.slug),
        safe(r.title),
        states[r.state] + ' · ' + (r.checked || '尚未核验') + (r.expired ? ' · 已过期' : ''),
      );
      if (!demo) out.push('<' + repoUrl(r) + '>');
      if (r.reason) out.push(safe(r.reason));
      for (const [k, v] of Object.entries(rows(r))) out.push('- ' + k + ' · ' + safe(v));
      for (const [k, v] of Object.entries(labels)) {
        const hit = r.signals[k];
        out.push(
          '- ' +
            v +
            ' · ' +
            (hit
              ? safe(hit.text) +
                (demo ? '' : ' <' + encodeURI(r.readme.split('#')[0]) + '#L' + hit.line + '>')
              : unknown),
        );
      }
    }
    return download('AI-Radar-comparison.md', out.join('\n\n'));
  }
  const verify = action === 'verify';
  const ids = verify
    ? current.map((r) => r.item_id)
    : value
      ? [value]
      : [...document.querySelectorAll('.candidate:checked')].map((x) => x.value);
  if (!ids.length || ids.length > 5) return toast('请勾选 1 到 5 个候选项目');
  const button = $('#modal [data-action="verify"]');
  if (button) {
    button.disabled = true;
    button.textContent = '正在核验…';
  }
  try {
    const results = await api('repositories', { ids, online: verify });
    if (verify && !button?.isConnected) return;
    current = results;
    display();
  } catch (e) {
    if (button) {
      button.disabled = false;
      button.textContent = e.message + ' · 重试';
    } else throw e;
  }
}
