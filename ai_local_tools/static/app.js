// Vanilla, offline, no CDN. CSRF token comes from the auto cookie.
const csrf = () => (document.cookie.match(/(?:^|; )alt_csrf=([^;]*)/) || [])[1] || "";
document.querySelectorAll("form[method=post]").forEach(f => {
  const i = document.createElement("input"); i.type = "hidden"; i.name = "_csrf"; i.value = csrf(); f.append(i);
});
// Drag in single images or whole folders (webkitGetAsEntry walks folders).
const drop = document.querySelector("[data-drop]");
async function walk(entry, out) {
  if (entry.isFile) out.push(await new Promise(r => entry.file(r)));
  else if (entry.isDirectory) {
    const rd = entry.createReader();
    let batch;  // readEntries returns batches; loop until empty or big folders truncate
    while ((batch = await new Promise(r => rd.readEntries(r))).length)
      for (const e of batch) await walk(e, out);
  }
}
async function upload(files) {
  const imgs = [...files].filter(f => /\.(png|jpe?g|webp|bmp|tiff?)$/i.test(f.name));
  const msg = document.querySelector("[data-drop-msg]");
  if (!imgs.length) { msg.textContent = "No supported images in that drop."; return; }
  msg.textContent = `Adding ${imgs.length} image(s)…`;
  const fd = new FormData(); 
  imgs.forEach(f => fd.append("files", f, f.webkitRelativePath || f.name));
  const r = await fetch(`/api/v1/projects/${drop.dataset.project}/upload`, {method: "POST", body: fd, headers: {"X-CSRF": csrf()}});
  if (r.ok) location.reload(); else msg.textContent = "Upload failed: " + (await r.text()).slice(0, 200);
}
if (drop) {
  ["dragover", "dragenter"].forEach(e => drop.addEventListener(e, ev => { ev.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach(e => drop.addEventListener(e, () => drop.classList.remove("over")));
  drop.addEventListener("drop", async ev => {
    ev.preventDefault(); const out = [];
    for (const item of ev.dataTransfer.items) {
      const entry = item.webkitGetAsEntry && item.webkitGetAsEntry();
      if (entry) await walk(entry, out); else if (item.getAsFile()) out.push(item.getAsFile());
    }
    upload(out.length ? out : ev.dataTransfer.files);
  });
  document.querySelectorAll("[data-pick]").forEach(i => i.addEventListener("change", () => upload(i.files)));
}
// Before/after slider, flip, 1:1, checkerboard.
const cmp = document.querySelector("[data-compare]");
if (cmp) {
  const after = cmp.querySelector(".after"), handle = cmp.querySelector(".handle");
  const set = p => { p = Math.max(0, Math.min(100, p));
    after.style.clipPath = `inset(0 0 0 ${p}%)`; handle.style.left = p + "%";
    cmp.querySelector("[data-range]").value = p; };
  let down = false;
  const move = e => { const r = cmp.getBoundingClientRect(); set((e.clientX - r.left) / r.width * 100); };
  cmp.addEventListener("pointerdown", e => { if (e.target.type !== "range") { down = true; move(e); } });
  addEventListener("pointermove", e => down && move(e)); addEventListener("pointerup", () => down = false);
  cmp.querySelector("[data-range]").addEventListener("input", e => set(+e.target.value));
  set(50);
  let flipped = false;
  document.querySelector("[data-flip]").onclick = () => { flipped = !flipped; set(flipped ? 0 : 100); };
  document.querySelector("[data-zoom]").onclick = e => {
    cmp.classList.toggle("zoomed");
    const on = cmp.classList.contains("zoomed");
    cmp.querySelectorAll("img").forEach(i => i.style.width = on ? i.naturalWidth + "px" : "");
    e.target.textContent = on ? "Fit to window" : "1:1 zoom";
  };
  const chk = document.querySelector("[data-checker]");
  if (chk) chk.onclick = () => cmp.classList.toggle("checker");
}
// Live queue: poll status, reload only when counts change (no scroll reset otherwise).
if (document.querySelector("[data-live]")) {
  let last = "";
  setInterval(async () => {
    try { const s = await (await fetch("/api/v1/queue")).json();
      const key = JSON.stringify(s.runs) + s.paused;
      if (last && key !== last) location.reload(); last = key; } catch (e) {}
  }, 2500);
}
