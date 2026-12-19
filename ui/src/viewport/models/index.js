// Product id (catalogue) -> parametric model. Unknown ids fall back to a labelled generic body.
import { spot } from './spot.js';
import { spirit } from './spirit.js';
import { vz600i, trimbleX9, motioncamL, axisQ1809, lucidTriton, ts16, fiducial } from './sensors.js';
import { mat, C, box, group } from './kit.js';

const PLATFORMS = [[/spot/, spot], [/spirit/, spirit]];
const SENSORS = [[/vz-?600i/, vz600i], [/trimble-x[79]/, trimbleX9], [/motioncam/, motioncamL], [/q1809/, axisQ1809], [/trt245|triton|lucid/, lucidTriton], [/ts16|ts60|total/, ts16]];
const pick = (list, id) => list.find(([re]) => re.test(id ?? ''))?.[1];

export const platform = id => (pick(PLATFORMS, id) ?? (() => ({ root: group(box(0.6, 0.4, 0.3, mat(C.grey))), pose() {}, spin() {} })))();
export const sensor = id => (pick(SENSORS, id) ?? (() => group(box(0.15, 0.15, 0.15, mat(C.dark)))))();
export const known = id => !!(pick(PLATFORMS, id) || pick(SENSORS, id));
export { fiducial };
