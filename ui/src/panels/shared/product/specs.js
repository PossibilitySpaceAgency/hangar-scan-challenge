import { field, required, human, number } from '../../../fields.js';
import { esc, note, table } from '../../../format.js';
import { valueRow, chip, marker } from '../../../inspector/index.js';
import { fold } from '../../../inspector/groups.js';

// Rule-required rows always show, even when missing (README item 5). Other fields nobody has researched
// yet are listed once under Provenance instead of a row each (sidebar audit 12/18).
function missing(p,key,ctx) {
  const gap=p.gaps?.includes(key);
  if (!gap && !ctx.required.has(key)) { ctx.unrecorded.push(field(key).label); return ''; }
  const why=gap?'Vendor does not publish this field.':'Not researched yet.';
  return valueRow(field(key).label,gap?'Not published':'Not recorded','',marker('Unknown · '+why),key,why);
}

function scalar(p,key,v,ctx) {
  if (v?.v==null) return missing(p,key,ctx);
  let {label,unit}=field(key);
  let value=v.v;
  if (unit==='Hz' && value>=10000) {
    const scale=value>=1e6 ? 1e6 : 1e3;
    value/=scale;
    unit=scale===1e6?'M Hz':'k Hz';
  }
  return valueRow(label,value,unit,chip(v,p),key,v.cond);
}

function sections(p,ctx) {
  const values={...p.values};
  for (const alternatives of required(p)) {
    alternatives.forEach(k=>ctx.required.add(k));
    if (!alternatives.some(k=>values[k] || p.rows[k]?.length)) values[alternatives[0]]=null;
  }
  const out=new Map();
  for (const [key,v] of Object.entries(values)) {
    const group=field(key).group(p.kind,p.subtype);
    out.set(group,(out.get(group) ?? '')+scalar(p,key,v,ctx));
  }
  return out;
}

const names={noise:'Noise',accuracy:'Accuracy',setting:'Scan settings',footprint:'Footprint at distance',joint:'Joints'};
const headings={name:'Mode',kind:'Type',at_m:'At, m',w_m:'Width, m',h_m:'Height, m',spacing_mm:'Step, mm',mm:'mm',um:'µm',arcsec:'arcsec',um_per_m:'µm/m',ppm:'ppm'};
function header(k) {
  const {label,unit}=field(k);
  return esc(headings[k] ?? label+(unit?', '+unit:''));
}
function statement(p,key,rows) {
  if (!rows.length) return '';
  const keys=[...new Set(rows.flatMap(Object.keys))].filter(k=>!['cond','grade','src'].includes(k));
  const cells=rows.map(row=>[chip(row,p),...keys.map(k=>typeof row[k]==='number'?number(row[k]):esc(row[k] ?? '—'))]);
  return fold(names[key] ?? human(key),'<div class="statements">'+table(['',...keys.map(header)],cells)+'</div>',!['joint','setting'].includes(key));
}

export function specs(p) {
  const ctx={required:new Set(),unrecorded:[]};
  const groups=sections(p,ctx);
  const integration=groups.get('Integration');
  groups.delete('Integration');
  const order=['Imaging','Range','Range and rate','Measurement','Motion and payload','Beam','Endurance','Physical','Other fields'];
  const spec=order.map(k=>fold(k,groups.get(k),k!=='Other fields')).join('');
  const statements=Object.entries(p.rows).map(([k,rows])=>statement(p,k,rows)).join('');
  const caution=p.rows.accuracy || p.rows.noise ? note('Datasheet values are best case. Simulation derates live in the Sim profile.'):'';
  return {spec,performance:statements+caution,integration,unrecorded:ctx.unrecorded};
}
