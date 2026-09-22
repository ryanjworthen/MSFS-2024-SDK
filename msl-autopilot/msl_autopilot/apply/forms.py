"""Extract form controls from the live page into FormField records with stable selectors."""
from __future__ import annotations

import json
import logging
from typing import Any

from ..models import FormField

log = logging.getLogger(__name__)

EXTRACT_JS = r"""
() => {
  const out = [];
  const seen = new Set();
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const st = window.getComputedStyle(el);
    return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none';
  };
  const cssEscape = (s) => (window.CSS && CSS.escape) ? CSS.escape(s) : s.replace(/([^\w-])/g, '\\$1');
  const selectorFor = (el) => {
    const aid = el.getAttribute('data-automation-id');
    if (aid) {
      const sel = `[data-automation-id="${aid}"]`;
      if (document.querySelectorAll(sel).length === 1) return sel;
    }
    if (el.id && document.querySelectorAll('#' + cssEscape(el.id)).length === 1) return '#' + cssEscape(el.id);
    const name = el.getAttribute('name');
    if (name) {
      const sel = `${el.tagName.toLowerCase()}[name="${name}"]`;
      if (document.querySelectorAll(sel).length === 1) return sel;
    }
    const aria = el.getAttribute('aria-label');
    if (aria) {
      const sel = `${el.tagName.toLowerCase()}[aria-label="${aria.replace(/"/g, '\\"')}"]`;
      if (document.querySelectorAll(sel).length === 1) return sel;
    }
    const parts = [];
    let node = el;
    while (node && node.nodeType === 1 && parts.length < 8) {
      let part = node.tagName.toLowerCase();
      if (node.id) { parts.unshift('#' + cssEscape(node.id)); break; }
      const sibs = Array.from(node.parentNode ? node.parentNode.children : []).filter(n => n.tagName === node.tagName);
      if (sibs.length > 1) part += `:nth-of-type(${sibs.indexOf(node) + 1})`;
      parts.unshift(part);
      node = node.parentNode;
    }
    return parts.join(' > ');
  };
  const labelFor = (el) => {
    const bits = [];
    const lb = el.getAttribute('aria-labelledby');
    if (lb) lb.split(/\s+/).forEach(id => { const n = document.getElementById(id); if (n) bits.push(n.innerText || n.textContent); });
    if (el.id) document.querySelectorAll(`label[for="${cssEscape(el.id)}"]`).forEach(l => bits.push(l.innerText));
    const wrap = el.closest('label');
    if (wrap) bits.push(wrap.innerText);
    if (el.getAttribute('aria-label')) bits.push(el.getAttribute('aria-label'));
    if (!bits.length) {
      let n = el;
      for (let i = 0; i < 4 && n; i++) {
        n = n.parentElement;
        if (!n) break;
        const lab = n.querySelector('label, legend, [data-automation-id$="Label"], .label, h3, h4');
        if (lab && lab.innerText && lab.innerText.length < 200) { bits.push(lab.innerText); break; }
      }
    }
    const desc = el.getAttribute('aria-describedby');
    if (desc) desc.split(/\s+/).forEach(id => { const n = document.getElementById(id); if (n && n.innerText.length < 200) bits.push('(' + n.innerText + ')'); });
    return bits.map(s => (s || '').replace(/\s+/g, ' ').trim()).filter(Boolean).join(' ').slice(0, 300);
  };
  const push = (el, kind, extra) => {
    if (seen.has(el)) return; seen.add(el);
    const rec = Object.assign({
      selector: selectorFor(el), kind, label: labelFor(el), name: el.getAttribute('name') || '',
      automation_id: el.getAttribute('data-automation-id') || '', placeholder: el.getAttribute('placeholder') || '',
      required: el.required || el.getAttribute('aria-required') === 'true' || /\*/.test(labelFor(el)),
      options: [], value: '', checked: null, visible: visible(el)
    }, extra || {});
    out.push(rec);
  };
  document.querySelectorAll('input, textarea, select, button, [role="combobox"], [role="listbox"], [role="radio"], [role="checkbox"], [contenteditable="true"]').forEach(el => {
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute('type') || '').toLowerCase();
    if (tag === 'input' && type === 'hidden') return;
    if (!visible(el) && type !== 'file') return;
    if (tag === 'select') {
      push(el, 'select', { options: Array.from(el.options).map(o => o.text.trim()).filter(Boolean).slice(0, 80), value: el.options[el.selectedIndex] ? el.options[el.selectedIndex].text.trim() : '' });
    } else if (tag === 'textarea' || el.getAttribute('contenteditable') === 'true') {
      push(el, 'textarea', { value: (el.value || el.innerText || '').slice(0, 500) });
    } else if (tag === 'input') {
      if (type === 'checkbox') push(el, 'checkbox', { checked: el.checked });
      else if (type === 'radio') push(el, 'radio', { checked: el.checked, options: [el.value] });
      else if (type === 'file') push(el, 'file', {});
      else if (type === 'submit' || type === 'button') push(el, 'button', { value: el.value || '' });
      else if (el.getAttribute('role') === 'combobox' || el.getAttribute('aria-autocomplete')) push(el, 'custom_select', { value: el.value || '' });
      else push(el, ['email','tel','number','date','url','password'].includes(type) ? type : 'text', { value: (el.value || '').slice(0, 300) });
    } else if (tag === 'button') {
      const role = el.getAttribute('role');
      if (role === 'combobox' || el.getAttribute('aria-haspopup') === 'listbox') push(el, 'custom_select', { value: (el.innerText || '').trim().slice(0, 200) });
      else push(el, 'button', { value: (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 120) });
    } else {
      const role = el.getAttribute('role');
      if (role === 'combobox' || role === 'listbox') push(el, 'custom_select', { value: (el.innerText || '').trim().slice(0, 200) });
      else if (role === 'radio') push(el, 'radio', { checked: el.getAttribute('aria-checked') === 'true', options: [(el.innerText || '').trim()] });
      else if (role === 'checkbox') push(el, 'checkbox', { checked: el.getAttribute('aria-checked') === 'true' });
    }
  });
  return out;
}
"""

PAGE_TEXT_JS = "() => (document.body ? document.body.innerText : '').replace(/\\n{3,}/g, '\\n\\n').slice(0, 12000)"


def extract_fields(page) -> list[FormField]:
    raw: list[dict[str, Any]] = page.evaluate(EXTRACT_JS)
    fields = []
    for r in raw:
        try:
            fields.append(FormField(**r))
        except Exception as e:  # noqa: BLE001
            log.debug("skip field %s: %s", r, e)
    return fields


def page_text(page) -> str:
    try:
        return page.evaluate(PAGE_TEXT_JS)
    except Exception:  # noqa: BLE001
        return ""


def fields_for_prompt(fields: list[FormField]) -> str:
    rows = []
    for f in fields:
        if f.kind == "button":
            rows.append(f"BUTTON {f.selector} :: {f.value or f.label}")
            continue
        opt = f" options={json.dumps(f.options[:40])}" if f.options else ""
        val = f" value={json.dumps(f.value[:80])}" if f.value else ""
        chk = f" checked={f.checked}" if f.checked is not None else ""
        req = " REQUIRED" if f.required else ""
        rows.append(f"{f.kind.upper()} {f.selector} :: label={json.dumps(f.label)} name={f.name} aid={f.automation_id}{req}{opt}{val}{chk}")
    return "\n".join(rows)
