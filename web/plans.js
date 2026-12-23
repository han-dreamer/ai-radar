import { $, api, esc, names, button as b, icon, toast } from './ui.js';

const codeText = { either: '不限链接', present: '附仓库链接', missing: '未找到仓库链接' };
const groups = {
  sources: '内容类型',
  all_topics: '同时包含',
  any_topics: '任意一个',
  exclude_topics: '排除主题',
};
const orderText = { relevance: '相关性', heat: '热度', latest: '最新' };
let original;

export function describe(p) {
  if (!p) return '';
  const bits = [p.days + ' 天', p.limit + ' 条证据上限', orderText[p.order]];
  for (const [k, label] of Object.entries(groups)) {
    if (p[k]?.length) bits.push(label + ' · ' + p[k].map((x) => names[x] || x).join('、'));
  }
  if (p.repo_link !== 'either') bits.push(codeText[p.repo_link]);
  if (p.terms?.length) bits.push('关键词 · ' + p.terms.join('、'));
  if (p.language) bits.push(p.language);
  if (p.min_stars) bits.push('Star ≥ ' + p.min_stars);
  if (p.pending?.length) bits.push('待核实 · ' + p.pending.join('、'));
  return bits.filter(Boolean).join('　/　');
}

function editor(p, topics, days) {
  const select = (id, values) =>
    `<select name="${id}">${Object.entries(values)
      .map(([k, v]) => `<option value="${k}" ${p[id] === k ? 'selected' : ''}>${v}</option>`)
      .join('')}</select>`;
  return `<div class="panel-title"><h3>${icon('layers', 17)} 研究条件</h3>${b('clearplan', '重置为自动识别', 'link')}</div>
 ${p.days !== days ? `<p class="hint">问题中识别到 ${p.days} 天，已优先采用。${b('restoreDays', '改回 ' + days + ' 天', 'link green', days)}</p>` : ''}
 <div class="formgrid">
 <label>范围（天）<input name="days" type="number" min="1" max="30" required value="${p.days}"></label>
 <label>证据上限<input name="limit" type="number" min="1" max="8" required value="${p.limit}"></label>
 <label>仓库关联${select('repo_link', codeText)}</label><label>排序${select('order', orderText)}</label>
 <label class="terms">关键词，任一匹配<input name="terms" placeholder="以逗号分隔，最多 5 个" value="${esc(p.terms.join(', '))}"></label>
 <label>项目语言<input name="language" placeholder="不限" value="${esc(p.language)}"></label>
 <label>最低 Star<input name="min_stars" type="number" min="0" max="1000000000" required value="${p.min_stars}"></label></div>
 ${Object.entries(groups)
   .map(
     ([k, label]) =>
       `<details ${p[k].length || k === 'sources' ? 'open' : ''}><summary>${label} <small>${p[k].length || '不限'}</small></summary><div class="chips">${(k === 'sources' ? Object.keys(names) : topics).map((t) => `<label><input type="checkbox" name="${k}" value="${esc(t)}" ${p[k].includes(t) ? 'checked' : ''}><span>${esc(names[t] || t)}</span></label>`).join('')}</div></details>`,
   )
   .join('')}
 ${p.pending.length ? `<p class="hint">待核实 · ${esc(p.pending.join('、'))}。这些条件没有作为筛选依据。</p>` : ''}
 <div class="actions"><small>按以上条件筛选后排序</small>${b('start', '应用并开始研究 ' + icon('arrow', 14), 'btn primary')}</div>`;
}

export function clearPlan() {
  original = null;
  $('#planForm')?.replaceChildren();
}
export async function preview(info) {
  const question = $('#question').value.trim(),
    days = Number($('#days').value),
    model = $('#model').checked;
  if (!question) return toast('请先输入问题');
  const field = $('#planForm');
  const plan = await api('plan', { question, days, model });
  if (
    !field.isConnected ||
    question !== $('#question').value.trim() ||
    model !== $('#model').checked ||
    days !== Number($('#days').value)
  )
    return;
  original = plan;
  field.innerHTML = editor(plan, info.topics, days);
  field.onchange = () => {
    for (const key in groups) {
      const first = field.querySelector('input[name="' + key + '"]');
      if (first)
        first.closest('details').querySelector('small').textContent =
          field.querySelectorAll('input[name="' + key + '"]:checked').length || '不限';
    }
  };
  field.onsubmit = (e) => e.preventDefault();
}
export function readPlan() {
  const form = $('#planForm');
  if (!original || !form?.children.length) return null;
  if (!form.reportValidity()) throw Error('请检查查询条件');
  const fd = new FormData(form);
  const p = { ...original };
  for (const key in groups) p[key] = fd.getAll(key);
  for (const key of ['days', 'limit', 'min_stars']) p[key] = Number(fd.get(key));
  for (const key of ['repo_link', 'order']) p[key] = fd.get(key);
  p.terms = fd
    .get('terms')
    .split(/[,，]/)
    .map((t) => t.trim())
    .filter(Boolean);
  if (p.terms.length > 5) throw Error('最多可以输入五个关键词');
  p.language = fd.get('language').trim() || null;
  return p;
}

document.addEventListener('input', (e) => {
  if (['question', 'days', 'model'].includes(e.target.id)) clearPlan();
});
