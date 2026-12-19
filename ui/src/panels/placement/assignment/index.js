import { installedCamera } from '../../../format.js';
import { D } from '../../../data.js';

export default {
  controls(f, { bind, state, set }) {
    const cams = D.layout?.inst?.cameras ?? [];
    const label = c => {
      const { mount, name } = installedCamera(c, D.catalog);
      return mount + ' · ' + name;
    };
    const o = { cam: state.selCam == null ? '' : cams[state.selCam]?.id ?? '' };
    bind(f, o, 'cam', { label: 'Camera', tip: 'Select a camera: its long frustum is drawn and its details appear in Results.', options: { none: '', ...Object.fromEntries(cams.map(c => [label(c), c.id])) } },
      v => set({ selCam: v === '' ? null : cams.findIndex(c => c.id === v), selCell: null }, 'select', 'view'));
  },
};
