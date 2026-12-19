// Prefer the drawer selection, then the submission assembly, then the first generated BOM.
import { D } from '../data.js';
import { state } from '../state.js';

export const SUBMISSION = 'ground-drone';
export const activeBom = () => D.boms?.find(a => a.assembly === state.assembly)
  ?? D.boms?.find(a => a.assembly === SUBMISSION) ?? D.boms?.[0];
