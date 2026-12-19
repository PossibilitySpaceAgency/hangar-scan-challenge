import { openMap } from '../../../chrome/map.js';
import { esc, note } from '../../../format.js';
import compareNotes from '../../sensors/compare/README.md?raw';

const displayName = id => id.split(/[._/-]+/).map(word =>
  word.charAt(0).toUpperCase() + word.slice(1)).join(' · ');

export default {
  results(el, { D, state, tip }) {
    const rows = (D.modules ?? []).filter(m => m.status === 'planned');
    rows.sort((a, b) => Number(b.stage === state.stage.toLowerCase()) -
      Number(a.stage === state.stage.toLowerCase()));
    const group = document.createElement('details');
    group.className = 'roadmap-group';
    const summary = document.createElement('summary');
    summary.textContent = 'Planned modules';
    tip(summary,'Show planned modules and their purposes.','left');
    group.append(summary);
    for (const m of rows) {
      const details = document.createElement('details');
      details.className = 'roadmap-entry';
      const title = document.createElement('summary');
      title.textContent = displayName(m.id) + ' · ' + m.stage;
      tip(title, 'Show or hide the proposed purpose of ' + m.id, 'left');
      details.append(title);
      details.insertAdjacentHTML('beforeend', note(esc(m.purpose)));
      const link = document.createElement('a');
      link.href = '/arch/system-map.html#module=' + encodeURIComponent(m.id);
      link.textContent = 'Locate in system map';
      link.onclick = e => { e.preventDefault(); openMap(m.id); };
      tip(link, 'Open ' + m.id + ' on the live map.', 'left');
      details.append(link);
      group.append(details);
    }
    const local = document.createElement('details');
    local.className = 'roadmap-entry';
    const localTitle = document.createElement('summary');
    localTitle.textContent = 'Sensor and platform comparison · Sensors';
    tip(localTitle,'Show the planned comparator.','left');
    local.append(localTitle);
    const description = compareNotes.split('\n').find(line => line.startsWith('Compare two'));
    if (description) local.insertAdjacentHTML('beforeend', note(esc(description)));
    group.append(local);
    el.append(group);
  },
};
