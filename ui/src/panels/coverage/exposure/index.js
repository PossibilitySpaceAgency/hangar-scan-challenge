import { facts, marker } from '../../../inspector/index.js';
import { esc, note, n1, n2 } from '../../../format.js';

const share = v => v == null ? 'Not reported' : n2(v) + ' %';
const section = (title, body) => '<details class="major" open><summary>' + title + '</summary>' + body + '</details>';

function summary(s, source) {
  return '<span class="badge state warn">Truth · Evaluation only</span>' +
    note('Installation · ' + esc(s.installation ?? 'Not recorded')) +
    note('Denominator · ' + esc(s.denominator ?? 'Not recorded')) +
    facts([
      ['Object surface', n1(s.area_m2), 'm²', source],
      ['≥ 1 view', share(s.views_ge1_pct), '', source],
      ['≥ 2 views', share(s.views_ge2_pct), '', source],
      ['≥ 3 views', share(s.views_ge3_pct), '', source],
      ['Unseen', share(s.unseen_pct), '', source],
      ['Unseen due to hangar', share(s.unseen_because_of_hangar_pct), '', source],
      ['Up-facing ≥ 2 views', share(s.up_facing_views_ge2_pct), '', source],
      ['Views lost to hangar', n2(s.views_lost_to_hangar_area_m2), 'm²', source],
    ]);
}

function bounds(bbox, source) {
  if (!bbox) return '';
  return section('Bounding-box occlusion', note('Design grid cells in the object bounding box.') +
    facts([
      ['Cells', bbox.cells, '', source],
      ['Seen', share(bbox.seen_pct), '', source],
      ['Hidden by hangar', share(bbox.hidden_by_hangar_pct), '', source],
      ['Out of frame', share(bbox.out_of_frame_pct), '', source],
      ['Below 3 due to hangar', share(bbox.below_3_views_because_of_hangar_pct), '', source],
    ]));
}

function selectedCamera(report, state, source) {
  if (state.study.mode !== 'modelCamera') return '';
  const camera = report.cameras?.[state.selCam ?? 0];
  return section('Selected camera', facts([[camera ?? 'Unknown', n1(report.stats.per_camera_m2?.[camera]), 'm²', source]]));
}

export default {
  results(el, { D, state }) {
    if (!['model', 'modelCamera', 'hidden'].includes(state.study?.mode)) {
      el.hidden = true;
      return;
    }
    const report = D.exposure;
    if (!report?.stats) {
      el.insertAdjacentHTML('beforeend', note('No matched offline exposure report for this installation and placement.'));
      return;
    }
    const s = report.stats;
    const source = marker('Offline truth · exposure.json · two-sided object surface samples', 'measured');
    el.insertAdjacentHTML('beforeend', summary(s, source) + selectedCamera(report, state, source) +
      bounds(s.bounding_box_occlusion, source) +
      section('Area by camera', facts(Object.entries(s.per_camera_m2 ?? {}).map(([id, area]) => [id, n1(area), 'm²', source]))));
  },
};
