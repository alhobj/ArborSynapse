(() => {
  const body = document.querySelector('#questions'), form = document.querySelector('#assessment-form');
  const defaultMode = document.querySelector('#default-mode');
  const tr = (en, nb) => document.documentElement.lang === 'nb' ? nb : en;
  let dirty = form.dataset.unsaved === 'true';
  function changed() { dirty = true; document.querySelector('#save-state').textContent = tr('Unsaved changes', 'Ulagrede endringer'); }
  function add(q = {}) {
    const row = document.querySelector('#question-row').content.firstElementChild.cloneNode(true);
    row.dataset.id = q.id || '';
    row.querySelector('.question-number').value = q.number || '';
    const maximum = row.querySelector('.maximum');
    const mode = row.querySelector('.scoring-mode');
    maximum.value = q.marks || '';
    mode.value = q.mode || (defaultMode.value === 'mixed' ? 'points' : defaultMode.value);
    function updateMode() {
      maximum.disabled = maximum.hidden = mode.value !== 'points';
    }
    mode.addEventListener('change', () => { updateMode(); defaultMode.value = 'mixed'; });
    updateMode();
    row.querySelector('.question-text').value = q.text || '';
    row.querySelector('.curriculum').value = q.curriculum || '';
    for (const input of row.querySelectorAll('.curriculum-nodes input')) input.checked = (q.curriculum_nodes || []).includes(input.value);
    for (const container of row.querySelectorAll('.saved-container')) container.hidden = !container.querySelector('input').checked;
    for (const [category, tags] of Object.entries(categories)) {
      const group = document.createElement(tags.length ? 'details' : 'div'), title = document.createElement(tags.length ? 'summary' : 'p');
      title.textContent = categoryOptions[category]?.label || (category === commandCategory ? tr('Action verbs', 'Handlingsverb') : category.replace(/([a-z])([A-Z])/g, '$1 $2')); group.append(title);
      if (!tags.length) title.textContent += tr(' · No configured values', ' · Ingen verdier er satt opp');
      for (const tag of tags) {
        const label = document.createElement('label'), input = document.createElement('input');
        input.type = 'checkbox'; input.dataset.category = category; input.value = tag;
        input.checked = (q.tags?.[category] || []).includes(tag);
        if (categoryOptions[category]?.multiple === false) input.addEventListener('change', () => { if(input.checked) for(const other of group.querySelectorAll('input')) if(other !== input) other.checked = false; });
        label.append(input, document.createTextNode(' ' + tag)); group.append(label);
      }
      row.querySelector('.tag-fields').append(group);
    }
    function count() {
      const tags = [...row.querySelectorAll('.tag-fields input:checked')].map(i => i.value);
      const links = [...row.querySelectorAll('.curriculum-nodes input:checked')].map(i => i.dataset.label.trim());
      row.querySelector('.tag-count').textContent = `(${tags.length + links.length})`;
      row.querySelector('.selected-classifications').textContent = [...tags, ...links].join(' · ') || tr('Unclassified', 'Uklassifisert');
      for (const group of row.querySelectorAll('.curriculum-group')) group.querySelector('summary .group-count').textContent = `(${group.querySelectorAll('input:checked').length} ${tr('selected', 'valgt')})`;
    }
    row.addEventListener('change', count); count();
    row.addEventListener('click', event => {
      const action = event.target.dataset.action;
      if (action === 'part') {
        const base = row.querySelector('.question-number');
        if (!base.value.trim()) { base.focus(); return; }
        const prefix = base.value.trim() + '.';
        const labels = new Set([...body.querySelectorAll('.question-number')].map(input => input.value.trim().toLowerCase()));
        let part = 1;
        while (labels.has((prefix + part).toLowerCase())) part++;
        const related = [...body.rows].filter(candidate =>
          candidate.querySelector('.question-number').value.trim().startsWith(prefix));
        const anchor = related.at(-1) || row;
        const newRow = add({number: prefix + part});
        anchor.after(newRow);
        newRow.querySelector('.scoring-mode').focus();
      } else if (action === 'up' && row.previousElementSibling) body.insertBefore(row, row.previousElementSibling);
      else if (action === 'down' && row.nextElementSibling) body.insertBefore(row.nextElementSibling, row);
      else if (action === 'remove' && confirm(tr('Remove this question? Saved marks prevent removal until cleared.', 'Vil du fjerne oppgaven? Tøm eventuelle registrerte resultater først.'))) row.remove();
      else return;
      changed();
    });
    body.append(row); return row;
  }
  for (const question of initialAssessment.questions || []) add(question);
  defaultMode.addEventListener('change', () => {
    const selected = defaultMode.value;
    if (selected === 'mixed') return;
    for (const mode of body.querySelectorAll('.scoring-mode')) {
      mode.value = selected;
      mode.dispatchEvent(new Event('change'));
    }
    defaultMode.value = selected;
  });
  document.querySelector('#add-question').addEventListener('click', () => { add().querySelector('input').focus(); changed(); });
  form.addEventListener('input', changed);
  form.addEventListener('change', changed);
  form.addEventListener('submit', event => {
    if (!body.children.length) { event.preventDefault(); alert(tr('Add at least one question.', 'Legg til minst én oppgave.')); return; }
    const questions = [...body.children].map(row => {
      const tags = {};
      for (const input of row.querySelectorAll('.tag-fields input:checked')) (tags[input.dataset.category] ||= []).push(input.value);
      return {id: row.dataset.id, number: row.querySelector('.question-number').value, marks: row.querySelector('.maximum').value, mode: row.querySelector('.scoring-mode').value,
        curriculum_nodes: [...row.querySelectorAll('.curriculum-nodes input:checked')].map(i => i.value),
        text: row.querySelector('.question-text').value, curriculum: row.querySelector('.curriculum').value, tags};
    });
    const confidence = {confidence: {enabled:document.querySelector('#assessment-confidence').checked,min:1,max:5}};
    document.querySelector('#payload').value = JSON.stringify({...confidence, assessment_type: document.getElementById('assessment-form').elements.namedItem('assessment_type').value, name: document.querySelector('#assessment-name').value,
      date: document.querySelector('#assessment-date').value, description: document.querySelector('#description').value,
      participants: [...document.querySelectorAll('.participant:checked')].map(i => i.value), questions});
    dirty = false;
  });
  window.addEventListener('beforeunload', e => { if (dirty) { e.preventDefault(); e.returnValue = ''; } });
})();
