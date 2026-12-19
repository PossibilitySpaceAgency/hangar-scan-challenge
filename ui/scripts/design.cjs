const fs=require('fs');
const path=require('path');

function styles(dir) {
  return fs.readdirSync(dir,{withFileTypes:true}).flatMap(entry=>{
    const file=path.join(dir,entry.name);
    if (entry.isDirectory()) return styles(file);
    return file.endsWith('.css')?[file]:[];
  });
}
exports.checkStyles=()=>{
  const src=path.join(__dirname,'../src');
  for (const file of styles(src)) {
    if (file===path.join(src,'theme.css')) continue;
    const css=fs.readFileSync(file,'utf8').replace(/\/\*[\s\S]*?\*\//g,'');
    if (/(?:^|[\s:(,])#[0-9a-f]{3,8}\b|\b(?:rgb|hsl)a?\(|font-family:\s*(?!var\(|inherit)[a-z"']/im.test(css))
      throw new Error('Use theme.css colour and font tokens in '+file);
  }
};
exports.checkStage=()=>{
  const root=getComputedStyle(document.documentElement);
  const errors=[];
  const token=name=>root.getPropertyValue('--'+name).trim();
  const probe=document.createElement('span');
  probe.style.color='var(--panel)';
  document.body.append(probe);
  const panel=getComputedStyle(probe).color;
  probe.remove();
  for (const el of document.querySelectorAll('.pnl')) {
    const style=getComputedStyle(el);
    if (style.backgroundColor!==panel || style.width!==token(el.matches('.res')?'right':'left')) errors.push('panel theme or width');
    if (style.fontFamily!==getComputedStyle(document.body).fontFamily) errors.push('panel font');
  }
  for (const row of document.querySelectorAll('.value-row')) {
    const v=row.querySelector('strong');
    if (row.children.length!==4 || !v) errors.push('incomplete value row');
    else if (!row.matches('.long,.missing') && (getComputedStyle(v).textAlign!=='right' || Number(getComputedStyle(v).fontWeight)<600)) errors.push('value alignment or weight');
  }
  return errors;
};
