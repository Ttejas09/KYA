// Keep each heading on the same page as the block after it.
// Paged.js often ignores break-after: avoid, which leaves a heading alone at the foot of a
// page. Before pagination, each heading (or run of headings) is wrapped with the block that
// follows it in a <div class="keep">, which may not break, but only when that block is short
// enough to move with it. A taller block may break across pages, so its heading stays put.
window.kyaKeepHeadings = function () {
  const LIMIT_MM = 110; // about 40% of a page's text area
  const COLUMN_MM = 172; // the text column, A4 less the margins
  const probe = document.createElement("div");
  probe.style.width = "100mm";
  document.body.appendChild(probe);
  const pxPerMm = probe.getBoundingClientRect().width / 100;
  probe.remove();
  const savedWidth = document.body.style.width;
  document.body.style.width = COLUMN_MM + "mm";
  const taken = new Set();
  for (const heading of document.querySelectorAll("h2, h3, h4")) {
    if (taken.has(heading) || heading.closest(".opener, .box, nav, .keep")) continue;
    const run = [heading];
    let next = heading.nextElementSibling;
    while (next && /^H[2-4]$/.test(next.tagName)) {
      run.push(next);
      taken.add(next);
      next = next.nextElementSibling;
    }
    const followerFits = next && next.getBoundingClientRect().height / pxPerMm <= LIMIT_MM;
    if (!followerFits && run.length === 1) continue;
    const keep = document.createElement("div");
    keep.className = "keep";
    heading.parentNode.insertBefore(keep, heading);
    for (const element of run) keep.appendChild(element);
    if (followerFits) keep.appendChild(next);
  }
  // Boxes and long figures that fit in half a page stay whole (book.css); taller ones may break.
  const TALL_MM = 230; // about a full page: anything shorter moves whole, never leaving an empty border
  for (const block of document.querySelectorAll(".box, figure.excerpt, figure.ladder, figure.capture")) {
    if (block.getBoundingClientRect().height / pxPerMm > TALL_MM) block.classList.add("tall");
  }
  document.body.style.width = savedWidth;
};
