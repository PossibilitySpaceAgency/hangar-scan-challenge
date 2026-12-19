import { products } from '../panels/sensors/catalog.js';
import { state,set,on,STAGES } from '../state.js';
import { D,envelopeStale,hasScore } from '../data.js';
import { closeMap } from './map.js';
import { tip } from './tip.js';

const tabs={Sensors:'Sensors',Placement:'Placement',Coverage:'Coverage',Envelope:'Run'};
const help={
  Scene:'Inspect the site map, search volume and assumptions.',
  Envelope:'Find the object. Choose sensors, placement, coverage or a saved envelope.',
  Sensors:'Shortlist up to five models and select one per modality. The installed layout remains frozen.',
  Placement:'Choose a layout and inspect camera mounts and fields of view.',
  Coverage:'Inspect overlap, directional views, hangar occlusion and model exposure.',
  Run:'Inspect the saved envelope against evaluation truth.',
  Scan:'Planned · sim.platforms and system.planning. Scan is disabled for the Envelope milestone.',
  Score:'Review recorded Judge checks and compare cases, worst first.'
};
export function goStage(stage) {
  document.querySelector('.stage-menu')?.remove();
  if (!STAGES.includes(stage) || (stage==='Score' && !hasScore())) return;
  closeMap();
  const layers={structure:stage!=='Coverage',volume:stage==='Scene' || stage==='Placement',
    fov:stage in tabs && stage!=='Envelope',coverage:stage==='Placement',
    envelope:stage==='Envelope' || stage==='Score',ghost:false};
  set({stage,layers,depthScore:false,selProduct:null,back:null,selCam:null,selCell:null,region:null,mask:null},'stage','select','view');
}

const cameraCount=()=>D.layout?.inst?.cameras?.length ?? 0;
function detail() {
  if (state.stage==='Sensors') {
    const {selected,shortlist}=products(D);
    return shortlist.length+' shortlisted · '+(selected?.model.split(' (')[0] ?? 'no selection');
  }
  if (state.stage==='Placement' || state.stage==='Coverage')
    return tabs[state.stage]+' · '+cameraCount()+' cameras';
  return D.env ? (D.env.meta.regions?.length ?? 0)+' regions' : 'Awaiting run';
}

export function mountTabs(host,menu=false) {
  if (!menu && !(state.stage in tabs)) return;
  const nav=document.createElement('nav');
  nav.className='subtabs';
  nav.setAttribute('aria-label','Envelope stages');
  for (const [id,name] of Object.entries(tabs)) {
    const b=document.createElement('button');
    b.textContent=name;
    b.dataset.target=id;
    b.setAttribute('aria-current',state.stage===id?'step':'false');
    b.onclick=()=>goStage(id);
    tip(b,help[name],'bottom');
    nav.append(b);
  }
  host.append(nav);
}

function toggleMenu(b) {
  const old=document.querySelector('.stage-menu');
  if (old) {old.remove();return;}
  const menu=document.createElement('div');
  menu.className='stage-menu menu show';
  menu.style.left=b.getBoundingClientRect().left+'px';
  menu.style.top='var(--bar-height)';
  document.body.append(menu);
  mountTabs(menu,true);
  menu.querySelector('button').focus();
}
function stageTip(group,disabled,stale) {
  if (group==='Score' && disabled) return 'Run a case to enable Score.';
  return help[group]+(stale?' Rerun with the active layout.':'');
}
function stageButton(el,group,label,stale=false) {
  const b=document.createElement('button');
  const envelope=group==='Envelope';
  const active=envelope?state.stage in tabs:state.stage===group;
  const disabled=group==='Scan' || (group==='Score' && !hasScore());
  b.className='chev'+(active?' on':'')+(stale?' stale':'');
  b.dataset.super=group;
  b.dataset.s=active?state.stage:group;
  b.setAttribute('aria-current',active?'step':'false');
  b.setAttribute('aria-disabled',String(disabled));
  b.textContent=group+(envelope?' ▾':'');
  const small=document.createElement('small');
  small.textContent=stale?'Stale layout':label;
  b.append(small);
  tip(b,stageTip(group,disabled,stale),'bottom');
  if (!disabled) b.onclick=()=>envelope?toggleMenu(b):goStage(group);
  el.append(b);
}
export function mountStrip(el) {
  document.addEventListener('pointerdown',e=>{
    if (!e.target.closest('.stage-menu,[data-super=Envelope]')) document.querySelector('.stage-menu')?.remove();
  });
  document.addEventListener('keydown',e=>{
    if (e.key==='Escape') document.querySelector('.stage-menu')?.remove();
  });
  const draw=()=>{
    el.replaceChildren();
    const stale=envelopeStale(),cells=D.layout?.cov?.denominator_cells;
    stageButton(el,'Scene',cells?cells.toLocaleString('en-US')+' cells':'Site map');
    stageButton(el,'Envelope',detail(),stale && !['Sensors','Placement','Coverage'].includes(state.stage));
    stageButton(el,'Scan','Planned');
    stageButton(el,'Score',hasScore()?'Offline truth':'Awaiting run',stale);
  };
  ['stage','data'].forEach(t=>on(t,draw));
  draw();
}
