/*
  The top bar and the footer are written ONCE, here, and shared by every page.
  To add a page or change a link, edit the lists below. You don't need to touch the HTML files.
*/
(function () {
  var GITHUB = 'https://github.com/piitex/RenGL';
  // Pages in a subfolder (docs/) say how to get back to the top: <script src="../js/layout.js" data-root="../">
  var ROOT = (document.currentScript && document.currentScript.getAttribute('data-root')) || '';
  var IN_DOCS = document.currentScript && document.currentScript.hasAttribute('data-root');

  // [label, file]. The page you are on is highlighted automatically.
  var PAGES = [
    ['Features', 'features.html'],
    ['Editor', 'editor.html'],
    ['Code', 'code.html'],
    ['Docs', 'docs/index.html'],
    ['Products', 'products.html'],
    ['Get started', 'index.html#start']
  ];

  var FOOTER_LINKS = [
    ['GitHub', GITHUB],
    ['Documentation', 'docs/index.html'],
    ['Maven Central', 'https://central.sonatype.com/artifact/io.github.piitex/RenGL'],
    ['License', GITHUB + '/blob/main/LICENSE'],
    ['Report an issue', GITHUB + '/issues']
  ];

  var here = IN_DOCS ? 'docs/index.html' : location.pathname.split('/').pop() || 'index.html';

  var links = PAGES.map(function (p) {
    var current = p[1] === here ? ' aria-current="page"' : '';
    return '<a href="' + ROOT + p[1] + '"' + current + '>' + p[0] + '</a>';
  }).join('');

  var header =
    '<header class="nav" id="top">' +
      '<div class="wrap nav-inner">' +
        '<a href="' + ROOT + 'index.html" class="brand" aria-label="RenGL home">' +
          '<img src="' + ROOT + 'assets/favicon.svg" alt="" width="28" height="28"><span>RenGL</span>' +
        '</a>' +
        '<button class="nav-toggle" aria-label="Menu" aria-expanded="false" aria-controls="nav-links"><span></span><span></span></button>' +
        '<nav id="nav-links" class="nav-links">' + links +
          '<a class="btn btn-small btn-ghost" href="' + GITHUB + '" target="_blank" rel="noopener">GitHub ↗</a>' +
        '</nav>' +
      '</div>' +
    '</header>';

  var footerLinks = FOOTER_LINKS.map(function (l) {
    var outside = /^https?:/.test(l[1]);
    return '<a href="' + (outside ? l[1] + '" target="_blank" rel="noopener' : ROOT + l[1]) + '">' + l[0] + '</a>';
  }).join('');

  var footer =
    '<div class="wrap footer-inner">' +
      '<div>' +
        '<a href="' + ROOT + 'index.html" class="brand"><img src="' + ROOT + 'assets/favicon.svg" alt="" width="24" height="24"><span>RenGL</span></a>' +
        '<p class="small">Built on Java.</p>' +
      '</div>' +
      '<nav class="footer-links" aria-label="Footer">' +
        ['features', 'editor', 'code', 'products'].map(function (n) {
          return '<a href="' + ROOT + n + '.html">' + n.charAt(0).toUpperCase() + n.slice(1) + '</a>';
        }).join('') + footerLinks +
      '</nav>' +
    '</div>';

  // This script sits at the top of <body>, so the bar appears with the first paint.
  document.body.insertAdjacentHTML('afterbegin', header);
  document.addEventListener('DOMContentLoaded', function () {
    var f = document.getElementById('site-footer');
    if (f) f.innerHTML = footer;
  });
})();
