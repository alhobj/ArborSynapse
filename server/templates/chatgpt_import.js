document.querySelector('#copy-chatgpt-prompt')?.addEventListener('click', async () => {
  const prompt = document.querySelector('#chatgpt-prompt');
  const status = document.querySelector('#chatgpt-copy-status');
  try {
    await navigator.clipboard.writeText(prompt.value);
    status.textContent = {{ tr('Prompt copied. Attach your test paper in your chosen AI tool.', 'Prompten er kopiert. Legg ved prøven i din valgte KI.')|tojson }};
  } catch (_) {
    prompt.focus(); prompt.select();
    status.textContent = {{ tr('Prompt selected. Press Ctrl+C (Command+C on Mac) to copy it.', 'Prompten er merket. Trykk Ctrl+C (Command+C på Mac) for å kopiere.')|tojson }};
  }
});
