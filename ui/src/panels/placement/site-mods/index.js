import { D } from '../../../data.js';

export default {
  controls(f, { monitor, bind }) {
    const mods = D.layout?.inst?.site_modifications ?? [];
    const patterns = D.modules?.find(m => m.id === "design.patterns");
    monitor(f, "Patterns", patterns?.purpose || "Patterned surface module status.", () => patterns?.status ?? "unavailable");
    bind(f, { apply: mods.some(m => m.kind === "pattern") }, "apply", {
      label: "Apply patterns", tip: "Pair every patterned run with the same run without patterns.",
      off: "planned. Sim measures range changes and cannot show a gain from texture yet",
    });
    monitor(f, "Pair runs", "Repeat the same layout and case without patterns.", () => "With / without");
    monitor(f, 'Applied', 'Site modifications recorded in the installation (patterned surfaces and similar).', () => (mods.length ? mods.map(m => m.name ?? m.kind ?? 'mod').join(', ') : 'none'));
  },
};
