import './style.css';

class Control {
  constructor(element) {
    this.element = element;
    this.listeners = new Map();
  }
  on(event, fn) {
    if (!this.listeners.has(event)) this.listeners.set(event, []);
    this.listeners.get(event).push(fn);
    return this;
  }
  emit(event, value) {
    for (const fn of this.listeners.get(event) ?? []) fn({ value, target: this });
  }
  set hidden(value) { this.element.hidden = value; }
  set disabled(value) {
    this.element.querySelectorAll('input,select,button').forEach(input => { input.disabled = value; });
    this.element.classList.toggle('control-disabled', !!value);
  }
}

class Container extends Control {
  addFolder({ title, expanded = true }) {
    const details = document.createElement('details');
    details.className = 'control-folder';
    details.open = expanded;
    const heading = document.createElement('summary');
    heading.className = 'control-heading';
    heading.textContent = title;
    const content = document.createElement('div');
    content.className = 'control-content';
    details.append(heading, content);
    this.content.append(details);
    return new Container(details, content);
  }
  constructor(element, content = element) {
    super(element);
    this.content = content;
  }
  addButton({ title }) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'control-button';
    button.textContent = title;
    this.content.append(button);
    const control = new Control(button);
    Object.defineProperty(control, 'disabled', { set: value => { button.disabled = value; } });
    button.addEventListener('click', () => control.emit('click'));
    return control;
  }
  addBinding(model, key, opts = {}) {
    const row = document.createElement('div');
    row.className = 'control-row';
    const label = document.createElement('span');
    label.className = 'control-label';
    label.textContent = opts.label ?? key;
    // Tooltips are attached to this label by the panel context.
    const field = document.createElement('div');
    field.className = 'control-field';
    field.addEventListener('focusin', () => label._tippy?.show());
    field.addEventListener('focusout', event => {
      if (!field.contains(event.relatedTarget)) label._tippy?.hide();
    });
    row.append(label, field);
    this.content.append(row);
    const control = new Control(row);
    const update = value => {
      model[key] = value;
      control.emit('change', value);
    };
    control.refresh = buildField(field, label.textContent, model, key, opts, update);
    control.refresh();
    return control;
  }
}

function makeInput(field, type, label) {
  const input = document.createElement('input');
  input.type = type;
  input.setAttribute('aria-label', label);
  field.append(input);
  return input;
}

function numericBounds(input, opts) {
  if (opts.min != null) input.min = opts.min;
  if (opts.max != null) input.max = opts.max;
  input.step = opts.step ?? 'any';
}

function buildOptions(field, label, model, key, options, update) {
  const select = document.createElement('select');
  select.setAttribute('aria-label', label);
  const entries = Object.entries(options);
  entries.forEach(([name], i) => select.add(new Option(name, String(i))));
  select.addEventListener('change', () => update(entries[+select.value][1]));
  field.append(select);
  return () => { select.value = String(entries.findIndex(([, v]) => v === model[key])); };
}

function buildInterval(field, label, model, key, opts, update) {
  const inputs = ['min', 'max'].map(part => {
    const input = makeInput(field, 'range', label + ' ' + part);
    numericBounds(input, opts);
    input.addEventListener('input', () => {
      const next = { ...model[key], [part]: +input.value };
      if (next.min > next.max) next[part] = next[part === 'min' ? 'max' : 'min'];
      update(next);
      refresh();
    });
    return input;
  });
  const output = document.createElement('output');
  field.append(output);
  const refresh = () => {
    inputs[0].value = model[key].min;
    inputs[1].value = model[key].max;
    output.value = model[key].min + ' – ' + model[key].max;
  };
  return refresh;
}

function buildNumber(field, label, model, key, opts, update) {
  const type = opts.min != null && opts.max != null ? 'range' : 'number';
  const input = makeInput(field, type, label);
  numericBounds(input, opts);
  const output = document.createElement('output');
  input.addEventListener('input', () => {
    output.value = input.value;
    update(+input.value);
  });
  if (type === 'range') field.append(output);
  return () => { input.value = model[key]; output.value = model[key]; };
}

function buildField(field, label, model, key, opts, update) {
  if (opts.readonly) {
    const output = document.createElement('output');
    field.append(output);
    return () => { output.value = String(model[key] ?? ''); };
  }
  if (opts.options) return buildOptions(field, label, model, key, opts.options, update);
  const value = model[key];
  if (typeof value === 'boolean') {
    const input = makeInput(field, 'checkbox', label);
    input.addEventListener('change', () => update(input.checked));
    return () => { input.checked = !!model[key]; };
  }
  if (value && typeof value === 'object' && 'min' in value && 'max' in value)
    return buildInterval(field, label, model, key, opts, update);
  if (typeof value === 'number') return buildNumber(field, label, model, key, opts, update);
  const input = makeInput(field, 'text', label);
  input.addEventListener('change', () => update(input.value));
  return () => { input.value = model[key] ?? ''; };
}

export class Pane extends Container {
  constructor({ container }) {
    const root = document.createElement('div');
    root.className = 'native-pane';
    container.append(root);
    super(root);
  }
  dispose() { this.element.remove(); }
}
