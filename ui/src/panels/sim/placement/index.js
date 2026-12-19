import { suite } from '../suite.js';
import { loadCase } from '../../../data.js';

export default {
  summary: ({ state }) => state.placement ?? '',
  controls(f, { state, D, bind, monitor }) {
    const c = state.caseName;
    const poses = suite?.case.find(x => x.id === c)?.placements ?? [];
    const names = new Set(D.index.cases.find(x => x.case === c)?.placements.map(x => x.placement));
    poses.filter(x => !x.held_out).forEach(x => names.add(x.name));
    if (!names.size) return monitor(f, 'Pose', 'Select a case first.', () => 'Unavailable');
    const options = Object.fromEntries([...names].map(n => [n + (poses.find(x => x.name === n)?.held_out ? ' (replay)' : ''), n]));
    bind(f, { pose: state.placement }, 'pose', { label: 'Placement', options, tip: 'Choose the saved placement or target for Run.' }, p => loadCase(c, p));
    const pose = poses.find(x => x.name === state.placement);
    if (pose?.x != null && !pose.held_out) monitor(f, 'X / Y / yaw', 'Configured simulation pose, in metres and degrees.', () => pose.x + ' m / ' + pose.y + ' m / ' + pose.yaw + '°');
  },
};
