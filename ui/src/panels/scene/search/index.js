export default {
  controls(f, { D, monitor }) {
    const c = D.layout?.cov;
    monitor(f, 'Layout', 'Choose a different installation in Placement.', () => D.layout?.name ?? 'No study');
    if (!c) return;
    monitor(f, 'Cells XYZ', 'Grid dimensions before exclusions.', () => c.grid.shape.join(' × '));
    monitor(f, 'Grid pitch', 'Distance between cell centres.', () => c.grid.pitch_m + ' m');
    monitor(f, 'Crane X', 'Bridge position used for empty-room coverage.', () => c.crane_x_m == null ? 'Unknown' : c.crane_x_m + ' m');
  },
};
