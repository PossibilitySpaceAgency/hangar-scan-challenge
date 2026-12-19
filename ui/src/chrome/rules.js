import './rules.css';
import { esc } from '../format.js';
import { getText } from '../api.js';
import { ready } from '../shell/sec/submit.js';
import { ic } from '../shell/icons.js';
import { tip } from './tip.js';

// Only the reader-facing sections of the local digest. Never interpolate source HTML.
function listItem(item, inline) {
  const value = item[1] ? ' value="' + item[1] + '"' : '';
  return `<li${value}>${inline(item[2])}</li>`;
}

function readerLines(text) {
  return text.split(/\r?\n/).map(s => s.trim()).filter(s => s && !s.startsWith('**Downloaded file:') && !s.startsWith('Nothing on this page'));
}

function renderDigest(text) {
  const inline = s => esc(s).replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>').replace(/`([^`]+)`/g, '<code>$1</code>');
  let html = '', visible = false, block = '';
  const group = tag => {
    if (block === tag) return;
    if (block) html += `</${block}>`;
    if (tag) html += `<${tag}>`;
    block = tag;
  };
  for (const line of readerLines(text)) {
    if (line.startsWith('## ')) {
      group('');
      const title = line.slice(3).split(' — ')[0];
      visible = ['Brief', 'Environment', 'Sample submission', 'FAQ', 'Upload Submissions'].includes(title);
      if (visible) html += `<h3>${esc(title)}</h3>`;
      continue;
    }
    if (!visible) continue;

    if (line.startsWith('|')) {
      if (/^[| :\-]+$/.test(line)) continue;
      const cell = block === 'table' ? 'td' : 'th';
      group('table');
      html += '<tr>' + line.slice(1,-1).split('|').map(s => `<${cell}>${inline(s.trim())}</${cell}>`).join('') + '</tr>';
      continue;
    }
    const item = line.match(/^(?:(\d+)\.|-) (.+)/);
    if (item) {
      group(item[1] ? 'ol' : 'ul');
      html += listItem(item, inline);
      continue;
    }
    group('');
    html += line.startsWith('### ') ? `<h4>${inline(line.slice(4))}</h4>` : `<p>${inline(line)}</p>`;
  }
  group('');
  return html && '<p class="note">Summary of the challenge brief and FAQ. Consult the original brief for exact wording.</p>' + html;
}

function filter(list, query) {
  if (!query) return;
  const pattern = new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'ig');
  let matches = 0;
  for (const row of list.querySelectorAll('p,h3,h4,li,tr')) {
    if (!row.textContent.toLowerCase().includes(query.toLowerCase())) {
      row.hidden = true;
      continue;
    }
    matches++;
    const walker = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      const parts = node.data.split(pattern);
      const hits = node.data.match(pattern);
      if (!hits) continue;
      const fragment = document.createDocumentFragment();
      fragment.append(parts[0]);
      hits.forEach((hit,i) => {
        const mark = document.createElement('mark');
        mark.textContent = hit;
        fragment.append(mark, parts[i+1]);
      });
      node.replaceWith(fragment);
    }
  }
  if (!matches) list.textContent = 'No matching rules.';
}

export function mountRules() {
  const btn = document.getElementById('rules-btn'), dlg = document.getElementById('rules'), q = document.getElementById('rules-q'), list = document.getElementById('rules-list');
  tip(btn, 'Search the challenge rules.', 'bottom');
  dlg.querySelector('.secondary-close').innerHTML = ic('x');
  let digest;
  const draw = () => {
    list.innerHTML = digest || '<p>Rules digest unavailable on this server.</p>';
    if (digest) filter(list, q.value.trim());
    list.parentElement.scrollTop = 0;
  };
  btn.onclick = async () => {
    const readiness = dlg.querySelector('.readiness');
    readiness.open = false;
    readiness.querySelector('div').innerHTML = ready();
    list.textContent = 'Loading rules…';
    dlg.showModal();
    q.focus();
    if (!digest) digest = renderDigest(await getText('/api/rules').catch(() => '') || '');
    draw();
  };
  q.addEventListener('input', () => {
    dlg.querySelector('.readiness').open = false;
    draw();
  });
  dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });
}
