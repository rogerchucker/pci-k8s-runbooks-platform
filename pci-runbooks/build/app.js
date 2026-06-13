// Client-side search + mobile menu. Zero dependencies, runs from a static file.
(function () {
  var docs = window.RUNBOOKS || [];
  var q = document.getElementById("q");
  var results = document.getElementById("results");
  var sel = -1, hits = [];

  function score(d, terms) {
    var hay = (d.title + " " + d.category + " " + d.summary + " " + d.pci.join(" ") + " " + d.text).toLowerCase();
    var s = 0;
    for (var i = 0; i < terms.length; i++) {
      var t = terms[i]; if (!t) continue;
      if (d.title.toLowerCase().indexOf(t) >= 0) s += 10;
      if (d.pci.join(" ").toLowerCase().indexOf(t) >= 0) s += 8;
      if (d.summary.toLowerCase().indexOf(t) >= 0) s += 4;
      var idx = hay.indexOf(t);
      if (idx >= 0) s += 2; else return -1; // all terms must match
    }
    return s;
  }
  function snippet(d, term) {
    var i = d.text.toLowerCase().indexOf(term);
    if (i < 0) return d.summary;
    var start = Math.max(0, i - 40);
    return (start > 0 ? "…" : "") + d.text.slice(start, start + 120) + "…";
  }
  function render() {
    if (!hits.length) { results.innerHTML = '<div class="empty">No matching runbooks</div>'; results.classList.add("show"); return; }
    results.innerHTML = hits.map(function (h, i) {
      return '<a href="' + h.d.slug + '.html" class="' + (i === sel ? "sel" : "") + '">' +
        '<div class="r-title">' + h.d.title + '</div>' +
        '<div class="r-snip">' + h.snip + "</div></a>";
    }).join("");
    results.classList.add("show");
  }
  function run() {
    var v = q.value.trim().toLowerCase();
    if (!v) { results.classList.remove("show"); hits = []; sel = -1; return; }
    var terms = v.split(/\s+/);
    hits = docs.map(function (d) { return { d: d, s: score(d, terms), snip: snippet(d, terms[0]) }; })
      .filter(function (h) { return h.s >= 0; })
      .sort(function (a, b) { return b.s - a.s; })
      .slice(0, 8);
    sel = -1; render();
  }
  if (q) {
    q.addEventListener("input", run);
    q.addEventListener("keydown", function (e) {
      if (!hits.length) return;
      if (e.key === "ArrowDown") { sel = (sel + 1) % hits.length; render(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { sel = (sel - 1 + hits.length) % hits.length; render(); e.preventDefault(); }
      else if (e.key === "Enter" && sel >= 0) { location.href = hits[sel].d.slug + ".html"; }
      else if (e.key === "Escape") { results.classList.remove("show"); q.blur(); }
    });
    document.addEventListener("click", function (e) {
      if (!results.contains(e.target) && e.target !== q) results.classList.remove("show");
    });
    // "/" focuses search
    document.addEventListener("keydown", function (e) {
      if (e.key === "/" && document.activeElement !== q) { q.focus(); e.preventDefault(); }
    });
  }
  var menu = document.getElementById("menu");
  var sb = document.querySelector(".sidebar");
  if (menu) menu.addEventListener("click", function () { sb.classList.toggle("open"); });
})();
