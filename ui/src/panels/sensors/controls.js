import { esc } from '../../format.js';

export function picker(root,label,options,current,help,change) {
  const field=document.createElement('label');
  field.dataset.help=help;
  field.innerHTML='<span>'+esc(label)+'</span><select aria-label="'+esc(label)+'"></select>';
  const input=field.querySelector('select');
  for(const [id,name] of options) input.add(new Option(name,id));
  input.value=current;
  input.disabled=options.length<2;
  if (options.length===1) field.dataset.help+=' Only one available option.';
  input.onchange=()=>change(input.value);
  root.append(field);
}

export function slider(root,label,value,min,max,help,change) {
  const field=document.createElement('label');
  field.dataset.help=help;
  field.innerHTML='<span>'+esc(label)+'</span><input type="range" aria-label="'+esc(label)+'" min="'+min+'" max="'+max+'" value="'+value+'"><output>'+value+'</output>';
  const input=field.querySelector('input');
  input.oninput=()=>{ field.querySelector('output').value=input.value; change(Number(input.value)); };
  root.append(field);
}
