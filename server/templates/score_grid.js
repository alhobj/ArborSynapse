/* Pure paste/validation functions are also exercised by the JavaScript tests. */
const ScoreGrid = (() => {
  function parse(value, maximum, mode = 'points', nb = false) {
    const raw = String(value).trim().toLowerCase();
    if (mode === 'level') {
      return !raw || ['low', 'medium', 'high', 'lav', 'middels', 'høy', 'l', 'm', 'h'].includes(raw)
        ? {} : {error: nb ? 'Skriv L, M eller H (lav, middels eller høy).' : 'Enter L, M or H (Low, Medium or High).'};
    }
    if (mode === 'text') return raw.length <= 1000 ? {} : {error: nb ? 'Maks 1000 tegn.' : 'Enter at most 1000 characters.'};
    const aliases = {'': 'pending', a: 'absent', e: 'exempt', m: 'missing', p: 'pending'};
    const status = aliases[raw] || raw;
    if (['absent', 'exempt', 'missing', 'pending'].includes(status)) return {status, score: null};
    const normalized = raw.replace(',', '.');
    const score = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(normalized) ? Number(normalized) : NaN;
    if (!Number.isFinite(score) || score < 0 || score > maximum) return {error: nb ? `Skriv 0–${maximum}, eller A, E, M, P.` : `Enter 0–${maximum}, or A, E, M, P.`};
    return {status: 'graded', score};
  }
  function paste(text, rows, columns, startRow, startCol, nb = false) {
    let lines = text.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n');
    if (lines.length > 1 && lines.at(-1) === '') lines.pop(); // Excel's trailing line terminator is not an extra student.
    const block = lines.map(line => line.split('\t'));
    if (!block.length || !block[0].length || block.some(row => row.length !== block[0].length)) throw Error(nb ? 'Lim inn et rektangulært område med like mange kolonner på hver rad.' : 'Paste a rectangular block with the same number of columns in every row.');
    if (startRow + block.length > rows || startCol + block[0].length > columns) throw Error(nb ? 'Det innlimte området går utenfor tabellen. Ingen celler ble endret.' : 'The pasted block extends beyond the grid. No cells were changed.');
    return block;
  }
  function parseConfidence(value, nb = false) {
    const raw = String(value).trim();
    if (raw === '') return {rating: null};
    return /^[1-5]$/.test(raw) ? {rating: Number(raw)} : {error: nb ? 'Skriv et heltall fra 1 til 5, eller la feltet stå tomt.' : 'Enter a whole number from 1 to 5, or blank for Not recorded.'};
  }
  return {parse, paste, parseConfidence};
})();
if (typeof module !== 'undefined') module.exports = ScoreGrid;
if (typeof document !== 'undefined') (() => {
  const table = document.querySelector('#score-grid'), form = document.querySelector('#scores-form');
  const body = table.tBodies[0];
  const originalRows = [...body.rows];
  const inputs = row => [...row.querySelectorAll('[data-col]')];
  let rows = originalRows.map(inputs);
  const scoreRows = rows.map(row => row.filter(input => !input.dataset.confidence));
  const state = document.querySelector('#save-state'), message = document.querySelector('#grid-message');
  let dirty = form.dataset.unsaved === 'true';
  const nb = document.documentElement.lang === 'nb';
  const tr = (en, no) => nb ? no : en;
  const dialog = document.getElementById('feedback-dialog');
  const editor = document.getElementById('feedback-editor');
  let editing = null;
  table.addEventListener('click', event => {
    const button = event.target.closest('[data-expand-feedback]');
    if (!button) return;
    editing = button.parentElement.querySelector('textarea');
    document.getElementById('feedback-dialog-context').textContent = editing.getAttribute('aria-label');
    editor.value = editing.value;
    dialog.showModal();
    editor.focus();
  });
  document.getElementById('feedback-apply').addEventListener('click', () => {
    if (editing.value !== editor.value) {
      editing.value = editor.value;
      editing.dispatchEvent(new Event('input', {bubbles: true}));
    }
    dialog.close();
  });
  dialog.querySelector('[data-close-feedback]').addEventListener('click', () => dialog.close());
  function validate(input) {
    const result = input.dataset.confidence ? ScoreGrid.parseConfidence(input.value, nb) : ScoreGrid.parse(input.value, Number(input.dataset.max), input.dataset.mode, nb);
    input.setAttribute('aria-invalid', result.error ? 'true' : 'false');
    document.getElementById(input.getAttribute('aria-describedby')).textContent = result.error ? `${input.getAttribute('aria-label')}: ${result.error}` : '';
    return result;
  }
  function totals() {
    scoreRows.forEach((cells, i) => {
      const row = cells.filter(input => input.dataset.mode === 'points');
      const values = row.map(input => ScoreGrid.parse(input.value, Number(input.dataset.max)));
      let label = tr('Incomplete', 'Ufullstendig');
      if (!row.length) label = '—';
      else if (values.some(v => v.error)) label = tr('Invalid entry', 'Ugyldig verdi');
      else if (values.every(v => v.status === 'exempt')) label = tr('Exempt', 'Fritatt');
      else if (values.every(v => ['absent', 'exempt'].includes(v.status))) label = tr('Absent', 'Fravær');
      else if (values.every(v => ['missing', 'exempt'].includes(v.status))) label = tr('Missing', 'Mangler');
      else if (values.every(v => ['graded', 'exempt'].includes(v.status))) {
        const earned = values.reduce((sum, v) => sum + (v.score || 0), 0);
        const max = values.reduce((sum, v, c) => sum + (v.status === 'exempt' ? 0 : Number(row[c].dataset.max)), 0);
        label = `${Number(earned.toFixed(8))}/${Number(max.toFixed(8))}`;
      }
      originalRows[i].querySelector('.row-total').textContent = label;
    });
  }
  function changed() { dirty = true; state.textContent = tr('Unsaved changes. Save before generating dashboards.', 'Ulagrede endringer. Lagre før du genererer elevrapporter.'); totals(); }
  function moveStudent(row, target, after) {
    if (!target || target === row) return;
    body.insertBefore(row, after ? target.nextElementSibling : target);
    rows = [...body.rows].map(inputs);
    rows.forEach((cells, index) => {
      cells.forEach(cell => { cell.dataset.row = index; });
    });
    changed();
    row.querySelector('[data-drag-handle]').focus({preventScroll: true});
    message.textContent = tr(`Moved student to row ${row.sectionRowIndex + 1}. Paste in the displayed order.`, `Eleven ble flyttet til rad ${row.sectionRowIndex + 1}. Lim inn i rekkefølgen som vises.`);
  }
  let draggedRow = null, dropTarget = null;
  function clearDropTarget() {
    dropTarget?.classList.remove('drop-before', 'drop-after');
    dropTarget = null;
  }
  function rowUnderPointer(event) {
    const row = event.target.closest('tr');
    return row?.parentElement === body && row !== draggedRow ? row : null;
  }
  table.addEventListener('dragstart', event => {
    const handle = event.target.closest('[data-drag-handle]');
    if (!handle) return;
    draggedRow = handle.closest('tr');
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', 'Reorder student');
  });
  table.addEventListener('dragover', event => {
    clearDropTarget();
    if (!draggedRow) return;
    dropTarget = rowUnderPointer(event);
    if (!dropTarget) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
    dropTarget.classList.add(draggedRow.sectionRowIndex < dropTarget.sectionRowIndex ? 'drop-after' : 'drop-before');
  });
  table.addEventListener('drop', event => {
    if (!draggedRow) return;
    const target = rowUnderPointer(event);
    event.preventDefault();
    clearDropTarget();
    if (target) moveStudent(draggedRow, target, draggedRow.sectionRowIndex < target.sectionRowIndex);
    draggedRow = null;
  });
  table.addEventListener('dragend', () => {
    clearDropTarget();
    draggedRow = null;
  });
  table.addEventListener('keydown', event => {
    if (!event.altKey || !['ArrowUp', 'ArrowDown'].includes(event.key) ||
        !event.target.matches('[data-drag-handle]')) return;
    event.preventDefault();
    const row = event.target.closest('tr');
    const down = event.key === 'ArrowDown';
    moveStudent(row, down ? row.nextElementSibling : row.previousElementSibling, down);
  });
  table.addEventListener('change', event => { if (event.target.matches('[data-suggested-grade]')) changed(); });
  table.addEventListener('input', e => { if (e.target.matches('[data-col]')) { validate(e.target); changed(); } });
  table.addEventListener('paste', e => {
    if (!e.target.matches('[data-col]')) return;
    if (e.target.dataset.mode === 'text' && !e.clipboardData.getData('text/plain').includes('\t') &&
        !/<table\b/i.test(e.clipboardData.getData('text/html'))) return;
    e.preventDefault();
    const r = Number(e.target.dataset.row), c = Number(e.target.dataset.col);
    try {
      const block = ScoreGrid.paste(e.clipboardData.getData('text/plain'), rows.length, rows[0].length, r, c, nb);
      for (let dr = 0; dr < block.length; dr++) for (let dc = 0; dc < block[dr].length; dc++) {
        rows[r + dr][c + dc].value = block[dr][dc].trim(); validate(rows[r + dr][c + dc]);
      }
      message.textContent = tr(`Pasted ${block.length} rows × ${block[0].length} columns. Review and save.`, `Limte inn ${block.length} rader × ${block[0].length} kolonner. Kontroller og lagre.`); changed();
    } catch (error) { message.textContent = error.message; }
  });
  table.addEventListener('keydown', e => {
    if (!e.target.matches('[data-col]')) return;
    if (e.target.dataset.mode === 'text') return;
    let r = Number(e.target.dataset.row), c = Number(e.target.dataset.col);
    if (e.key === 'Enter') r += e.shiftKey ? -1 : 1;
    else if (e.key === 'ArrowDown') r++;
    else if (e.key === 'ArrowUp') r--;
    else if (e.key === 'ArrowLeft') c--;
    else if (e.key === 'ArrowRight') c++;
    else return;
    e.preventDefault(); const next = rows[r]?.[c]; if (next) { next.focus(); next.select(); }
  });
  form.addEventListener('submit', e => {
    const invalid = rows.flat().filter(input => validate(input).error);
    if (invalid.length) { e.preventDefault(); invalid[0].focus(); message.textContent = tr('Correct the highlighted entry before saving.', 'Rett den markerte cellen før du lagrer.'); return; }
    document.querySelector('#payload').value = JSON.stringify(scoreRows.map(row => row.map(input => input.value)));
    document.querySelector('#student-order').value = JSON.stringify([...body.rows].map(row => row.dataset.studentId));
    dirty = false;
  });
  document.querySelector('#generate-form').addEventListener('submit', e => {
    if (dirty) { e.preventDefault(); message.textContent = tr('Save results before generating dashboards.', 'Lagre resultatene før du genererer elevrapporter.'); }
  });
  window.addEventListener('beforeunload', e => { if (dirty) { e.preventDefault(); e.returnValue = ''; } });
  totals();
})();
