import { scan, seek, depth, duration } from '../../../scan.js';
import { on, state } from '../../../state.js';
import { tip } from '../../../chrome/tip.js';

export function mountTimeline(host) {
  const tr=document.createElement('div');
  tr.className='tr';
  host.after(tr);
  tr.innerHTML='<button class="vb flat">Play</button><input type="range" min="0" step="0.1" aria-label="Instrument time"><select aria-label="Playback rate"><option>1x</option><option selected>10x</option><option>60x</option></select><span class="tm"></span>';
  const [play,slider,speed,time]=tr.children;
  let timer;
  function stop() {
    clearInterval(timer); timer=null; play.textContent='Play';
  }
  function paint() {
    slider.value=scan.time;
    time.textContent=scan.time.toFixed(1)+' / '+duration().toFixed(1)+' s';
    if (scan.time>=duration()) stop();
  }
  play.onclick=()=>{
    if (timer) return stop();
    if (scan.time>=duration()) seek(0);
    play.textContent='Pause';
    let prev=performance.now();
    timer=setInterval(()=>{
      const now=performance.now();
      seek(scan.time+(now-prev)*parseFloat(speed.value)/1000);
      prev=now;
    },75);
  };
  slider.oninput=()=>seek(+slider.value);
  function sync() {
    stop();
    host.style.display=depth()?'none':'';
    const finalCloud=state.stage==='Cloud';
    tr.style.display=depth() && !finalCloud?'':'none';
    slider.max=duration();
    for (const [el,text] of [[play,'Play or pause the recorded instrument timeline.'],[slider,'Scrub instrument seconds. Green stations are active.'],[speed,'Fast-forward instrument time.']]) {
      el.disabled=!duration();
      tip(el,duration()?text:'Run a scan with timing data to enable playback.','top');
    }
    paint();
  }
  on('timeline',paint); on('scan',sync); on('stage',sync); sync();
}
