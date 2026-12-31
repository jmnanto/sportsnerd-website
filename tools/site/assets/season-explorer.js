(() => {
  const get = id => document.getElementById(id);
  const seasons = JSON.parse(get('season-totals').textContent).reverse();
  const latest = seasons.at(-1);
  const include = get('include-current');
  const span = get('span'), start = get('start'), end = get('end'), metric = get('metric');
  const summary = get('explore-summary'), chart = get('explore-chart');
  const element = (tag, text, className) => {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const percent = (w, l, t) => (100 * (w + t / 2) / (w + l + t)).toFixed(1) + '%';
  const record = (w, l, t) => [w, l, ...(t ? [t] : [])].join('–');
  for (const [year] of seasons) {
    start.add(new Option(year, year));
    end.add(new Option(year, year));
  }
  end.selectedIndex = seasons.length - 1;
  const spanLabels = Array.from(span.options, option => option.textContent);
  function renderSummary(rows) {
    const total = index => rows.reduce((sum, row) => sum + row[index], 0);
    const w = total(1), l = total(2), t = total(3);
    const best = Math.max(...rows.map(row => row[1]));
    const leaders = rows.filter(row => row[1] === best).map(row => row[0]).join(', ');
    const wins = rows.filter(row => row[1] > row[2]).length;
    const stats = [
      ['Record', record(w, l, t)], ['Win percentage', percent(w, l, t)],
      ['Games played', w + l + t], ['Average wins', (w / rows.length).toFixed(1)],
      ['Winning seasons', wins + ' of ' + rows.length], ['Most wins', best + ' · ' + leaders]
    ];
    const list = element('dl', '', 'research-metrics');
    for (const [label, value] of stats) {
      const item = element('div', '');
      item.append(element('dt', label), element('dd', value));
      list.append(item);
    }
    summary.append(element('p', rows[0][0] + ' to ' + rows.at(-1)[0] + ' · ' + rows.length +
      ' completed ' + (rows.length === 1 ? 'season' : 'seasons')), list);
  }
  function draw(event) {
    get('range').hidden = span.value !== 'custom';
    if (start.selectedIndex > end.selectedIndex) {
      if (event?.target === start) end.selectedIndex = start.selectedIndex;
      else start.selectedIndex = end.selectedIndex;
    }
    const eligible = row => row[4] === 'complete' && (row !== latest || include?.checked !== false);
    const complete = seasons.filter(eligible);
    for (const [i, option] of [...span.options].entries()) {
      option.textContent = spanLabels[i] + (Number(option.value) > complete.length ? ' (up to ' + complete.length + ')' : '');
    }
    const full = span.value === 'custom'
      ? seasons.slice(start.selectedIndex, end.selectedIndex + 1).filter(eligible)
      : complete.slice(span.value === 'all' ? 0 : -Number(span.value));
    const rows = full.slice();
    if (include?.checked && latest[4] !== 'complete' &&
        (span.value !== 'custom' || end.selectedIndex === seasons.length - 1)) {
      rows.push(latest);
    }
    chart.replaceChildren();
    summary.replaceChildren();
    if (!full.length) {
      summary.textContent = 'No verified full seasons in this range. See the table for available results.';
    } else {
      renderSummary(full);
    }
    if (!rows.length) return;
    const percentage = metric.value === 'pct';
    const maximum = percentage ? 100 : Math.max(...rows.map(row => row[1] + row[2] + row[3]));
    const legend = element('p', '', 'season-legend');
    const keys = percentage ? ['Win percentage'] : ['Wins', 'Losses', ...(rows.some(row => row[3]) ? ['Ties'] : [])];
    for (const key of keys) legend.append(element('span', key));
    legend.append(element('b', percentage ? '0–100%' : '0–' + maximum + ' games'));
    for (const [year, wins, losses, ties, status] of rows.slice().reverse()) {
      const row = element('div', '', 'season-bar');
      const track = element('span', '', 'season-track');
      track.setAttribute('aria-hidden', 'true');
      const segments = percentage ? [parseFloat(percent(wins, losses, ties))] : [wins, losses, ties];
      for (const count of segments) {
        const bar = element('span', '');
        bar.style.width = count / maximum * 100 + '%';
        track.append(bar);
      }
      const label = element('span', year);
      if (status !== 'complete') {
        row.classList.add('in-progress');
        label.append(element('small', status === 'partial' ? 'Partial' : 'In progress'));
      }
      row.append(label, track, element('strong', percentage ?
        percent(wins, losses, ties) : record(wins, losses, ties)));
      chart.append(row);
    }
    chart.append(legend);
  }
  for (const control of [start, end, span, metric]) control.addEventListener('change', draw);
  include?.addEventListener('change', draw);
  draw();
  get('explore-controls').hidden = false;
})();
