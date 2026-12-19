// BOM prose is written for the repo: it cites decision rows "(D27 split)" and study paths
// ("Study: agents/research/…"). Judges read the modal, so drop those references for display only.
// The BOM PDF and config keep them (config is hashed into the scan revision; don't edit it).
export const judgeText = t => String(t ?? '')
  .replace(/\s*Study:\s*\S+\.?/g, '')
  .replace(/\s*\((?:D\d+\b[^()]*)\)/g, '')
  .replace(/\s+([.,;])/g, '$1')
  .trim();
