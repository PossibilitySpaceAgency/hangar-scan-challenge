// Catalogue suffixes are defined in config/README.md. A label never implies a value.
const units = {
  deg_per_s:'°/s',deg_per_h:'°/h',deg_per_m:'°/m',deg_s_rthz:'°/s/√Hz',
  steps_per_rev:'steps/rev', mm_at_50m:'mm at 50 m',mm_at_15m:'mm at 15 m',mm_at_10m:'mm at 10 m',mps2:'m/s²',mps:'m/s',
  m2:'m²',m3:'m³',um:'µm',nm:'nm',m:'m',mm:'mm',px:'px',deg:'°',mrad:'mrad',
  arcsec:'arcsec',hz:'Hz',s:'s',h:'h',kg:'kg',w:'W',wh:'Wh',usd:'USD',pct:'%',n:'N',ug:'µg',
};
const names = {
  frac_ge1:'≥ 1 view',frac_ge2:'≥ 2 views',frac_ge3:'≥ 3 views',sep60:'Views ≥ 60° apart',
  denominator:'Search denominator',cells:'Grid cells',cells_roof_cavity:'Roof cavity cells',
  gsd_p50:'Median GSD',gsd_p95:'95th percentile GSD',gsd_max:'Maximum GSD',
  fov_h:'Horizontal FOV',fov_v:'Vertical FOV',ifov:'IFOV',range_min:'Minimum range',
  range_max:'Maximum range',ang_res_h:'Horizontal step',ang_res_v:'Vertical step',
  battery:'Runtime',charge:'Charge time',ip_rating:'Ingress protection',sensor_w:'Sensor width',
  accel_x:'X acceleration',accel_y:'Y acceleration',accel_z:'Z acceleration',
  sigma:'Standard deviation',full_dome:'Full dome time',capture:'Capture time',at:'Distance',
  tls:'TLS',imu:'IMU',uwb:'UWB',amr:'AMR',gsd:'Ground sampling distance',
};
export const human = text => String(text).replace(/[_-]/g,' ').replace(/^./,c=>c.toUpperCase())
  .replace(/\b(lidar|Lidar)\b/g,'LiDAR').replace(/\b(imu|uwb|tls|gsd|fov)\b/gi,c=>c.toUpperCase());

export function field(key) {
  const suffix=Object.keys(units).find(s=>key.endsWith('_'+s));
  const base=suffix ? key.slice(0,-suffix.length-1) : key;
  const match=base.match(/^(cavity_)?(?:views|frac)_ge(\d+)$/);
  const label=match ? (match[1]?'Roof cavity · ':'')+'≥ '+match[2]+' view'+(match[2]==='1'?'':'s') : names[base] ?? human(base);
  return {label,group:(kind,subtype)=>fieldGroup(kind,subtype,key),unit:key==='static_moment_max_nm'?'N·m':units[suffix] ?? ''};
}

function fieldGroup(kind,subtype,k) {
  if (/^(mount|interface|power|compat|host|indoor|obstacle)/.test(k)) return 'Integration';
  if (/^(battery|charge|flight_time|hover_time)/.test(k)) return 'Endurance';
  if (/^(mass|ip_rating|operating|footprint)/.test(k)) return 'Physical';
  if (/^(laser|beam|wavelength)/.test(k)) return 'Beam';
  if (/^(speed|accel|payload|reach|joint|stroke|lift|motion)/.test(k)) return 'Motion and payload';
  if (/^(range|work|point_rate)/.test(k)) return subtype==='tls'?'Range and rate':'Range';
  if (/^(resolution|pixel|fov|ifov|focal|sensor_w|distortion|frame_rate)/.test(k)) return subtype.includes('camera')?'Imaging':'Measurement';
  if (kind==='sensor' && /accuracy|error|rate|step|ang_res|sigma|capture|noise|channels/.test(k)) return 'Measurement';
  return 'Other fields';
}

const batteryKinds=['drone','legged','amr','humanoid','mobile-manipulator','lift'];
export function required({kind,subtype,values={}}) {
  const fields=[];
  if (subtype?.includes('camera')) fields.push(['resolution'],['fov_h_deg'],['fov_v_deg'],['range_min_m']);
  else if (kind==='sensor' && /lidar|tls|scanner|light|depth|profiler|distance/.test(subtype)) fields.push(['range_max_m'],['fov_h_deg'],['fov_v_deg'],['noise','accuracy']);
  // Show published motion data for every platform. Only infer missing articulation
  // fields where they apply, and keep battery and charging gaps visible below.
  if (kind==='platform') {
    if (['arm','mobile-manipulator','humanoid'].includes(subtype)) fields.push(['reach_m'],['joint']);
    fields.push(['payload_kg','payload_max_n']);
    if (batteryKinds.includes(subtype)) fields.push(['speed_max_mps','speed_x_mps']);
  }
  if (batteryKinds.includes(subtype) || values.battery_h || values.battery_wh) fields.push(['battery_h','hover_time_h','flight_time_h'],['charge_h']);
  return fields;
}
const numbers=new Intl.NumberFormat('en-US',{maximumFractionDigits:15});
const dollars=new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',minimumFractionDigits:0});
export const number=value=>Number.isFinite(value)?numbers.format(value):'—';
export const usd=value=>Number.isFinite(value)?dollars.format(value):'Unpriced';
