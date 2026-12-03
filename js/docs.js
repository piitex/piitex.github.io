/* The documentation pages: search, the sidebar, "On this page" and heading links. */
(function () {
  var root = document.body.dataset.docsRoot || '';

  // ---------- Sidebar: bring the current page into view; open and close it on small screens ----------
  var side = document.getElementById('docs-side');
  var current = side.querySelector('a[aria-current="page"]');
  if (current) {
    var offset = current.getBoundingClientRect().top - side.getBoundingClientRect().top;
    if (offset > side.clientHeight - 80) side.scrollTop = offset - side.clientHeight / 2;
  }
  var menu = document.querySelector('.docs-menu');
  menu.addEventListener('click', function () {
    var open = side.classList.toggle('open');
    menu.setAttribute('aria-expanded', String(open));
    document.documentElement.style.overflow = open ? 'hidden' : '';
    if (open && current) current.scrollIntoView({ block: 'center' });
  });

  // ---------- A "#" link beside each heading ----------
  document.querySelectorAll('.prose h2[id], .prose h3[id], .prose h4[id]').forEach(function (h) {
    var a = document.createElement('a');
    a.className = 'anchor';
    a.href = '#' + h.id;
    a.textContent = '#';
    a.setAttribute('aria-label', 'Link to this section');
    h.appendChild(a);
  });

  document.querySelectorAll('.toc-inline a').forEach(function (a) {
    a.addEventListener('click', function () { a.closest('details').open = false; });
  });

  // ---------- "On this page": highlight the section being read ----------
  var toc = document.querySelector('.docs-toc');
  var links = [].slice.call(toc.querySelectorAll('a'));
  if (links.length) {
    var heads = links.map(function (a) { return document.getElementById(decodeURIComponent(a.hash.slice(1))); });
    var active = null;
    var spy = function () {
      var i = 0;
      heads.forEach(function (h, n) { if (h.getBoundingClientRect().top < 120) i = n; });
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) i = links.length - 1;
      if (links[i] === active) return;
      if (active) active.classList.remove('active');
      active = links[i];
      active.classList.add('active');
      var top = active.offsetTop;
      if (top < toc.scrollTop + 40 || top > toc.scrollTop + toc.clientHeight - 40) toc.scrollTop = top - toc.clientHeight / 2;
    };
    window.addEventListener('scroll', spy, { passive: true });
    spy();
  }

  // ---------- Search (the index is loaded the first time the box is opened) ----------
  var box = document.createElement('div');
  box.className = 'search';
  box.hidden = true;
  box.innerHTML =
    '<div class="search-box" role="dialog" aria-modal="true" aria-label="Search the documentation">' +
      '<input type="search" placeholder="Search the documentation…" aria-label="Search" autocomplete="off" spellcheck="false">' +
      '<ul class="results" aria-live="polite"></ul>' +
      '<div class="search-hint"><span><kbd>↑</kbd> <kbd>↓</kbd> move</span><span><kbd>Enter</kbd> open</span><span><kbd>Esc</kbd> close</span></div>' +
    '</div>';
  document.body.appendChild(box);
  var input = box.querySelector('input');
  var list = box.querySelector('.results');
  var index = null, loading = false, selected = 0, opener = null;

  function load() {
    if (index || loading) return;
    loading = true;
    var s = document.createElement('script');
    s.src = root + 'search-index.js';
    s.onload = function () {
      index = window.DOCS_INDEX.map(function (e) {
        return { e: e, p: e.p.toLowerCase(), h: e.h.toLowerCase(), t: e.t.toLowerCase(), s: e.s.toLowerCase() };
      });
      run();
    };
    s.onerror = function () { loading = false; message('The search index could not be loaded.'); };
    document.head.appendChild(s);
  }

  function esc(s) { return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }

  function mark(text, words) {
    var re = new RegExp('(' + words.map(function (w) { return w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }).join('|') + ')', 'ig');
    return text.split(re).map(function (part, i) { return i % 2 ? '<mark>' + esc(part) + '</mark>' : esc(part); }).join('');
  }

  function score(x, words, whole) {
    var total = 0;
    for (var i = 0; i < words.length; i++) {
      var w = words[i], s = 0;
      if (x.p.indexOf(w) >= 0) s += x.h ? 12 : 40;
      if (x.h.indexOf(w) >= 0) s += 25;
      if (x.s.indexOf(w) >= 0) s += 3;
      var at = x.t.indexOf(w), count = 0;
      while (at >= 0 && count < 8) { count++; at = x.t.indexOf(w, at + w.length); }
      s += count;
      if (!s) return 0;
      total += s;
    }
    if (!x.h && x.p === whole) total += 200;
    if (x.h === whole) total += 80;
    if (x.p.indexOf(whole) === 0) total += x.h ? 10 : 40;
    return total;
  }

  function message(text) { list.innerHTML = '<li class="empty">' + esc(text) + '</li>'; }

  function run() {
    var whole = input.value.trim().toLowerCase();
    if (!whole) return message('Type a class, method or topic, for example “TableView” or “shadows”.');
    if (!index) return message('Loading…');
    var words = whole.split(/\s+/);
    var hits = [];
    index.forEach(function (x) {
      var s = score(x, words, whole);
      if (s) hits.push([s, x]);
    });
    hits.sort(function (a, b) { return b[0] - a[0]; });
    if (!hits.length) return message('Nothing found for “' + input.value.trim() + '”.');
    list.innerHTML = hits.slice(0, 20).map(function (hit) {
      var x = hit[1], e = x.e, at = -1;
      for (var i = 0; i < words.length && at < 0; i++) at = x.t.indexOf(words[i]);
      var from = Math.max(0, at - 50);
      var snippet = (from ? '…' : '') + e.t.slice(from, from + 130) + (e.t.length > from + 130 ? '…' : '');
      return '<li><a href="' + esc(root + e.u) + '">' +
        '<small>' + esc(e.s) + (e.h ? ' › ' + esc(e.p) : '') + '</small>' +
        '<strong>' + mark(e.h || e.p, words) + '</strong>' +
        '<span>' + mark(snippet, words) + '</span></a></li>';
    }).join('');
    select(0);
  }

  function select(n) {
    var items = list.querySelectorAll('a');
    if (!items.length) return;
    selected = (n + items.length) % items.length;
    items.forEach(function (a, i) { a.classList.toggle('sel', i === selected); });
    items[selected].scrollIntoView({ block: 'nearest' });
  }

  function open() {
    if (!box.hidden) return;
    opener = document.activeElement;
    box.hidden = false;
    document.documentElement.style.overflow = 'hidden';
    load();
    run();
    input.focus();
    input.select();
  }

  function close() {
    box.hidden = true;
    document.documentElement.style.overflow = side.classList.contains('open') ? 'hidden' : '';
    if (opener && opener.focus) opener.focus();
  }

  document.querySelectorAll('.search-open').forEach(function (b) { b.addEventListener('click', open); });
  input.addEventListener('input', run);
  box.addEventListener('click', function (e) { if (e.target === box || e.target.closest('a')) close(); });
  list.addEventListener('mousemove', function (e) {
    var a = e.target.closest('a');
    if (a) select([].indexOf.call(list.querySelectorAll('a'), a));
  });
  document.addEventListener('keydown', function (e) {
    var typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);
    if (((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') || (e.key === '/' && !typing)) {
      e.preventDefault();
      open();
    } else if (!box.hidden) {
      if (e.key === 'Escape') { e.preventDefault(); close(); }
      else if (e.key === 'ArrowDown') { e.preventDefault(); select(selected + 1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); select(selected - 1); }
      else if (e.key === 'Enter') {
        var a = list.querySelector('a.sel');
        if (a) { e.preventDefault(); a.click(); }
      } else if (e.key === 'Tab') { e.preventDefault(); input.focus(); }
    }
  });
})();
