"""Server-rendered pages. True-black, visual first, detail inline under
the item clicked. All user text escaped."""
import html, json
from .recipes import TOOL_STATUS
from . import routing

def e(x): return html.escape(str(x if x is not None else ""))
PLAIN = {"faithful-enhance":"Make it cleaner","upscale":"Make it bigger","background":"Cut the background",
 "expand-canvas":"Expand the canvas","object-remove":"Remove an object","face-restore":"Fix faces",
 "document-cleanup":"Clean a document","old-photo":"Restore an old photo","convert":"Convert format"}
def plain(recipe): return PLAIN.get(recipe, recipe)
def eta_text(seconds):
    if not seconds: return "—"
    s = round(seconds)
    return "under a minute" if s < 45 else f"{s}s" if s < 90 else f"{round(s/60)} min" if s < 5400 else f"{s/3600:.1f} h"
def rate_text(seconds):
    if not seconds: return ""
    return "under a second" if seconds < 1 else eta_text(seconds)
ICONS = {
 "enhance": '<circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4M5 5l3 3M16 16l3 3M19 5l-3 3M8 16l-3 3"/>',
 "upscale": '<path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"/>',
 "background": '<circle cx="12" cy="9" r="4"/><path d="M5 21c1-4 4-6 7-6s6 2 7 6"/>',
 "expand": '<rect x="7" y="7" width="10" height="10"/><path d="M3 3h5M3 3v5M21 3h-5M21 3v5M3 21h5M3 21v-5M21 21h-5M21 21v-5"/>',
 "face": '<circle cx="12" cy="12" r="9"/><path d="M9 10h.01M15 10h.01M8.5 15c1 1.2 6 1.2 7 0"/>',
 "document": '<path d="M7 3h8l4 4v14H7zM15 3v4h4M10 12h6M10 16h6"/>',
 "oldphoto": '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M3 18l5-5 4 4 3-3 6 6"/>',
 "convert": '<path d="M4 8h13l-3-3M20 16H7l3 3"/>',
}
def icon(k): return f'<svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[k]}</svg>'

def kaggle_note(store):
    """The engine's own words, so the page can never claim more than health()."""
    from .engines import KaggleEngine
    return KaggleEngine(store.cfg).health()["detail"]

def routing_bar(store):
    st = routing.status(store); gpu, q, mode = st["gpu"], st["quota"], st["mode"]
    label = store.cfg.get("gpu_label", "local GPU")
    dot = {"busy": "queued", "free": "done", "unknown": ""}[gpu["state"]]
    gpu_text = {"busy": f"{label} busy", "free": f"{label} free", "unknown": f"{label} state unknown"}[gpu["state"]]
    quota_text = (f"Kaggle {q['quota_hours_remaining']:g} of {q['weekly_quota_hours']:g} h left"
                  if q["quota_hours_remaining"] is not None else "Kaggle quota not read yet")
    btns = "".join(f'<button name=mode value={m} class="{"primary" if m == mode else ""}" aria-pressed="{"true" if m == mode else "false"}">{t}</button>'
                   for m, t in (("auto","Auto"),("local","Local only"),("kaggle","Kaggle only")))
    return f"""<div class=routebar><form method=post action=/api/v1/routing class=segmented aria-label="Where jobs run">
<span class="small muted rb-label">Run jobs</span>{btns}</form>
<span class=status><span class="dot {dot}"></span>{e(gpu_text)}</span>
<span class="small muted">{e(quota_text)} · resets Sat 00:00 UTC</span></div>"""

def shell(store, title, body, active="library", project_id=None):
    st = store.status()
    projects = store.q("""SELECT p.*,COUNT(a.id) n FROM projects p LEFT JOIN assets a ON a.project_id=p.id
                          GROUP BY p.id ORDER BY p.name""")
    nav = "".join(f'<li><a href="{u}"{" aria-current=page" if active==k else ""}>{t}'
                  f'{"<span class=count>"+str(st["runs"].get("queued",0))+"</span>" if k=="queue" else ""}</a></li>'
                  for k, t, u in (("library","Library","/"),("queue","Queue","/queue"),("qa","QA","/qa"),
                                  ("duplicates","Duplicates","/duplicates"),("settings","Settings / GPU","/settings")))
    plist = "".join(f'<li><a href="/?project={p["id"]}"{" aria-current=page" if p["id"]==project_id else ""}>'
                    f'<span>{e(p["name"])}</span><span class=count>{p["n"]}</span></a></li>' for p in projects) \
            or '<li class="muted small" style="padding:12px">No projects yet</li>'
    engine = store.cfg.get("engine", "mock")
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>{e(title)} · AI Local Tools</title>
<link rel=icon href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 32 32%27%3E%3Crect width=%2732%27 height=%2732%27 rx=%277%27 fill=%27black%27 stroke=%27%23e9b44c%27 stroke-width=%273%27/%3E%3C/svg%3E"><link rel=stylesheet href=/static/app.css></head><body><div class=shell>
<aside class=side><div class=brand><span class=mark>AI</span><b>AI Local<br>Tools</b></div>
<p class=tag>Your images, improved on your own machine.</p>
<nav aria-label=Main><ul class=nav>{nav}</ul></nav>
<h2>Projects</h2><ul class=projects>{plist}</ul>
<form method=post action=/api/v1/projects style="margin-top:16px;display:grid;gap:8px">
<label>New project<input name=name required placeholder="Random media"></label>
<button>Create project</button></form>
<p class="small muted engine-note" style="margin-top:24px">Engine: <b>{e(engine)}</b>{' (no AI model, no GPU)' if engine=='mock' else ''}<br>
127.0.0.1 only · on demand</p></aside>
<main>{routing_bar(store)}{body}</main></div><script src=/static/app.js></script></body></html>"""

def asset_status(store, asset_id):
    if store.one("""SELECT 1 x FROM installs i JOIN outputs o ON o.id=i.output_id JOIN runs r ON r.id=o.run_id
                    WHERE r.asset_id=? AND i.rolled_back_at IS NULL""", (asset_id,)): return "installed"
    r = store.one("SELECT status FROM runs WHERE asset_id=? ORDER BY id DESC", (asset_id,))
    return r["status"] if r else "original"

def tool_cards(selected=None):
    def card(value, key, title, desc, opts, checked=""):
        checked = "checked" if value == selected else ""
        return f"""<label class=tool><h3><input type=radio name=recipe value="{value}" {checked}> {icon(key)} {title}</h3>
<p>{desc}<br><span class=mono>{e(TOOL_STATUS[value])}</span></p><span class=opts>{opts}</span></label>"""
    if selected not in TOOL_STATUS: selected = "faithful-enhance"
    return "".join([
     card("faithful-enhance","enhance","Make it cleaner","Same size, same look — compression mush cleaned, detail back. The faithful one.",
       '<label>Size<select name=enhance_size><option value=same>Same size (recommended)</option><option value=keep_2x>Keep 2x native</option></select></label>', "checked" if selected == "faithful-enhance" else ""),
     card("upscale","upscale","Make it bigger","Genuinely bigger, not a blurry stretch.",
       '<label>Target<select name=upscale_scale><option value=2>2x</option><option value=3>3x</option><option value=4>4x</option></select></label>'
       '<label>or longest edge px<input name=upscale_edge type=number min=0 placeholder="e.g. 3840"></label>'),
     card("background","background","Cut the background","Transparent, solid black, white, or your colour.",
       '<label>Result<select name=bg_mode><option value=transparent>Transparent PNG</option><option value=black>Solid black</option>'
       '<option value=white>Solid white</option><option value=custom>Custom colour</option></select></label>'
       '<label>Colour / feather<span class=row><input name=bg_color type=color value="#101820"><input name=bg_feather type=number step=0.5 min=0 max=8 value=1 style="width:80px"></span></label>'),
     card("expand-canvas","expand","Expand the canvas","Outpaint beyond the edges, or pad to a new aspect ratio.",
       '<label>Direction<select name=expand_direction><option value=all>All sides</option><option value=sides>Left + right</option>'
       '<option value=left>Left</option><option value=right>Right</option><option value=top>Top</option><option value=bottom>Bottom</option></select></label>'
       '<label>Amount % / aspect<span class=row><input name=expand_amount type=number value=25 min=5 max=200 style="width:90px">'
       '<select name=expand_aspect><option value="">No aspect</option><option>16:9</option><option>4:3</option><option>1:1</option><option>9:16</option><option>21:9</option></select></span></label>'),
     card("face-restore","face","Fix faces","Repair small or damaged faces. Painted object removal lives on each image.",
       '<label>Strength<input name=face_strength type=number step=0.1 min=0.1 max=1 value=0.7></label>'),
     card("document-cleanup","document","Clean a document","Straighten, auto-crop, whiten the paper, lift contrast. Real CPU work, instant.",
       '<label>Contrast<input name=doc_contrast type=number step=0.05 min=1 max=1.8 value=1.15></label>'),
     card("old-photo","oldphoto","Restore an old photo","Restore faded scans, optionally colourise.",
       '<label>Colourise<select name=old_colorize><option value=0>No, keep original tones</option><option value=1>Yes</option></select></label>'),
     card("convert","convert","Convert format","Batch format change with EXIF stripped. Originals untouched.",
       '<label>Format / quality<span class=row><select name=convert_format><option>webp</option><option>png</option><option>jpg</option></select>'
       '<input name=convert_quality type=number value=90 min=40 max=100 style="width:80px"></span></label>'),
    ])

def kaggle_why():
    """Eligibility where the choice is made, not only after a blocked submit
    or in the API. Generated from routing.KAGGLE so the page cannot drift
    from the gate (the busy note hand-listed two tools and missed background
    for a whole merge)."""
    rows = "".join(
        f'<li><b>{e(plain(r))}</b> — {"can run on Kaggle" if ok else "local only"}'
        f'<br><span class=muted>{e(why)}.</span></li>'
        for r, (ok, why) in routing.KAGGLE.items() if r not in routing.CPU_RECIPES)
    return ('<details class=kaggle-why><summary>What can run on Kaggle, and why</summary>'
            f'<ul class=small>{rows}</ul></details>')

def library(store, project_id=None, query="", status="", error="", notice="", recipe="", routing_pick=""):
    projects = store.q("SELECT * FROM projects ORDER BY name")
    if not projects:
        body = f"""{msg(error,notice)}<div class=top><div><h1>Library</h1>
<p class=muted>Enhance, upscale, cut out backgrounds, expand, clean up — tracked, resumable, local.</p></div></div>
<div class=empty><h2>Start with a project</h2><p>Create one first, then drag in single images<br>
or point it at a whole folder. Originals are never modified.</p></div>
<section style="margin-top:32px"><h2 style="margin-bottom:4px">The tools</h2><p class="muted small" style="margin-bottom:16px">Preview only — create a project above and these switch on.</p><fieldset disabled style="border:0;padding:0;margin:0;opacity:.65"><div class=tools>{tool_cards()}</div></fieldset></section>"""
        return shell(store, "Library", body)
    project = next((p for p in projects if p["id"] == project_id), projects[0]); pid = project["id"]
    assets = store.q("""SELECT a.*,c.name coll FROM assets a LEFT JOIN collections c ON c.id=a.collection_id
                        WHERE a.project_id=? ORDER BY c.name,a.rel_path""", (pid,))
    rows = [(a, asset_status(store, a["id"])) for a in assets]
    done = sum(1 for _, s in rows if s in ("done", "installed"))
    shown = [(a, s) for a, s in rows if (not query or query.lower() in a["rel_path"].lower())
             and (not status or s == status)]
    st = store.status(); pct = round(done / len(rows) * 100) if rows else 0
    gpu, policy = routing.probe_gpu(store.cfg), routing.policy_of(project)
    q = routing.quota(store.cfg, len(shown)); glabel = store.cfg.get("gpu_label", "local GPU")
    policy_text = {"ask": "Ask before any upload (default)", "allow": "Kaggle uploads allowed",
                   "never": "Never upload — this project stays on this machine"}[policy]
    busy_note = ""
    if gpu["state"] == "busy":
        left = f"{q['quota_hours_remaining']:g} h left this week" if q["quota_hours_remaining"] is not None else "quota left not read yet"
        busy_note = f"""<div class=route-note role=status><h2>{e(glabel)} busy — run on Kaggle free quota instead?</h2>
<p class=muted style="margin-top:8px">{e('; '.join(gpu.get('reasons') or ['GPU in use']))}. {len(shown)} image(s) is about
<b>{q['estimated_quota_hours']:g} quota hours</b> ({e(left)}; measured SeedVR2 rate — big upscales near 3x can take far longer, see "What can run on Kaggle" below).
<br>Eligible tools: {e(", ".join(plain(r) for r, (ok, _) in routing.KAGGLE.items() if ok))}. This project: <b>{e(policy_text)}</b>.
{"Kaggle is off for this project." if policy == "never" else "Pick Kaggle for this job below, or leave Auto on." if policy == "allow" else "Auto will not upload it silently — pick Kaggle for this job below to say yes once."}
<br>{e(kaggle_note(store))}</p></div>"""
    cards = "".join(f"""<article class=card><a href=/assets/{a['id']}>
<img src=/thumb/{a['id']} alt="{e(a['rel_path'])}" width=380 height=238 loading=lazy>
<span class=meta><span class=name title="{e(a['rel_path'])}">{e(a['rel_path'].split('/')[-1])}</span>
<span class="small muted">{e(a['coll'] or 'Loose images')} · {a['width']}×{a['height']}</span>
<span class=status><span class="dot {s}"></span>{s}</span></span></a></article>""" for a, s in shown)
    body = f"""{msg(error,notice)}
<div class=top><div><h1>{e(project['name'])}</h1>
<p class=muted>{done} / {len(rows)} finished · originals never modified</p>
<div class=bar role=progressbar aria-valuenow={pct} aria-valuemin=0 aria-valuemax=100><i style="width:{pct}%"></i></div></div>
<div class=row><span class=pill>Queue <b>{st['runs'].get('queued',0)}</b></span>
{('<span class=pill>Queue <b>paused</b></span>' if st['paused'] and st['runs'].get('queued',0)
  else '<span class=pill>Time left <b>'+eta_text(st['eta_seconds'])+'</b></span>')}</div></div>
<section class=drop data-drop data-project={pid}>
<h2>Add images — singles or whole folders</h2>
<p class=muted style="margin:8px 0 16px">Drag images or a folder anywhere onto this panel, pick them, or import a folder in place (nothing is moved).</p>
<div class=row>
<label>Single images<input type=file data-pick multiple accept="image/*"></label>
<label>Whole folder<input type=file data-pick webkitdirectory></label>
<form method=post action=/api/v1/projects/{pid}/import class=row>
<label>Or a folder path on this machine<input name=path required placeholder="<workspace>/images" size=28></label>
<button>Import folder</button></form></div>
<p class="small muted" data-drop-msg aria-live=polite style="margin-top:8px"></p></section>
{busy_note}<section class=panel style="margin-bottom:24px"><h2>Where this project may run</h2>
<p class="muted small" style="margin:8px 0 12px">Never-upload beats every other choice. Auto only uploads projects you allowed.</p>
<form method=post action=/api/v1/projects/{pid}/upload-policy class=row>
<label>Upload policy<select name=upload_policy>
<option value=ask {'selected' if policy=='ask' else ''}>Ask before any upload</option>
<option value=allow {'selected' if policy=='allow' else ''}>Allow Kaggle uploads</option>
<option value=never {'selected' if policy=='never' else ''}>Never upload</option></select></label>
<button>Save policy</button></form>{kaggle_why()}</section>
<section><h2 style="margin-bottom:4px">Pick a tool</h2>
<p class="muted small" style="margin-bottom:16px">Runs on every image shown below. Finished work is recognised by hash and never redone. Object removal: open an image and paint the mask.</p>
<form method=post action=/api/v1/queue><input type=hidden name=project_id value={pid}>
<input type=hidden name=q value="{e(query)}"><input type=hidden name=status value="{e(status)}">
<div class=tools>{tool_cards(recipe)}</div>
<div class=row style="margin-top:16px"><button class=primary{' disabled' if not shown else ''}>Queue {len(shown)} image(s)</button>
<label style="display:flex;gap:8px;align-items:center"><input type=checkbox name=chain_enhance value=1 style="min-height:auto">
Chain: enhance first, then this tool</label></div>
<fieldset class=job-route style="border:1px solid var(--color-border);border-radius:14px;padding:16px;margin-top:16px">
<legend class=small>This job only</legend><div class=row>
<label><input type=radio name=routing value="" {'checked' if routing_pick not in ('auto','local','kaggle') else ''} style="min-height:auto"> Use the switch above ({e(routing.global_mode(store))})</label>
<label><input type=radio name=routing value=auto {'checked' if routing_pick=='auto' else ''} style="min-height:auto"> Auto</label>
<label><input type=radio name=routing value=local {'checked' if routing_pick=='local' else ''} style="min-height:auto"> Local only</label>
<label><input type=radio name=routing value=kaggle {'checked' if routing_pick=='kaggle' else ''} style="min-height:auto" {'disabled' if policy=='never' else ''}> Kaggle only</label>
<label style="display:flex;gap:8px;align-items:center"><input type=checkbox name=queue_anyway value=1 style="min-height:auto"> Queue locally even if busy</label>
</div><p class="small muted" style="margin-top:8px">Mock is separate test/dev only, set in local config — a routing choice here means real local or Kaggle routing.</p>
</fieldset></form></section>
<section><div class=top style="margin-bottom:16px"><h2>Images <span class=muted>({len(shown)})</span></h2>
<form method=get class=row><input type=hidden name=project value={pid}>
<label>Search<input name=q value="{e(query)}" placeholder="name or scene"></label>
<label>Status<select name=status><option value="">All</option>
{''.join(f'<option {"selected" if status==s else ""}>{s}</option>' for s in ('original','queued','running','done','failed','installed'))}
</select></label><button>Filter</button></form></div>
{'<div class=grid>'+cards+'</div>' if cards else '<div class=empty><h2>No images here yet</h2><p>Drop some in above, or clear the filter.</p></div>'}
</section>
<section class=panel><h2>Export &amp; contact sheet</h2>
<p class="muted small" style="margin:8px 0 16px">Keepers copied out with hashes verified. Rename is a plan you approve at export — originals are never renamed.</p>
<div class=row><form method=post action=/api/v1/projects/{pid}/export class=row>
<label>Export folder<input name=path required placeholder="<workspace>/exports"></label><button>Export keepers</button></form>
<a class=btn href=/api/v1/projects/{pid}/contact-sheet>Contact sheet (PNG)</a>
<a class=btn href="/duplicates?project={pid}">Find near-duplicates</a></div></section>"""
    return shell(store, project["name"], body, "library", pid)

def msg(error="", notice=""):
    return (f'<div class=error role=alert>{e(error)}</div>' if error else "") + \
           (f'<div class=notice>{e(notice)}</div>' if notice else "")

def compare(store, asset_id, error="", notice=""):
    a = store.one("SELECT a.*,p.name pname FROM assets a JOIN projects p ON p.id=a.project_id WHERE a.id=?", (asset_id,))
    if not a: return shell(store, "Not found", '<div class=empty><h2>Image not found</h2><p><a href=/>Back to the library</a></p></div>')
    runs = store.q("""SELECT r.*,rc.name recipe,o.id oid,o.width ow,o.height oh,o.bytes obytes,o.is_keeper,o.path opath
        FROM runs r JOIN recipes rc ON rc.id=r.recipe_id LEFT JOIN outputs o ON o.run_id=r.id
        WHERE r.asset_id=? ORDER BY r.id DESC""", (asset_id,))
    latest = next((r for r in runs if r["oid"]), None)
    qa = {r["metric"]: r["value"] for r in store.q("SELECT * FROM qa WHERE output_id=?", (latest["oid"],))} if latest else {}
    QA_LABELS = {"mean_delta":"average change (0 = identical)","mean_shift":"brightness shift (0 = no relighting)",
     "psnr":"closeness to original (higher = closer)","ssim_global":"structure kept (1 = all of it)",
     "unchanged_pct":"% of pixels unchanged","transparent_pct":"% transparent","has_alpha":"has transparency"}
    stats = "".join(f'<div class=stat><b>{e("Yes" if v else "No") if k=="has_alpha" else e(v)}</b><span>{e(QA_LABELS.get(k, k.replace("_"," ")))}</span></div>'
                    for k, v in qa.items() if k not in ("width", "height")) or \
            '<p class=muted>No QA yet — queue a tool first.</p>'
    viewer = f"""<div class=compare data-compare>
<span class=tagba style="left:12px">Before<span class=tag-detail> · {a['width']}×{a['height']}</span></span>
<span class=tagba style="right:12px">After<span class=tag-detail> · {latest['ow']}×{latest['oh']} · {e(plain(latest['recipe']))} ({e(latest['engine'])})</span></span>
<img class=before src=/api/v1/assets/{a['id']}/image alt="Original {e(a['rel_path'])}" width={a['width']} height={a['height']}>
<img class=after src=/api/v1/outputs/{latest['oid']}/image alt="Result" width={latest['ow']} height={latest['oh']}>
<span class=handle></span>
<input data-range type=range min=0 max=100 value=50 aria-label="Before after slider"
 style="position:absolute;left:16px;right:16px;bottom:10px;width:calc(100% - 32px);z-index:3"></div>
<div class=row style="margin-top:12px"><button data-flip>Flip before / after</button>
<button data-zoom>1:1 zoom</button><button data-checker>Transparency checkerboard</button>
<a class=btn href=/api/v1/outputs/{latest['oid']}/image download>Download full quality</a>
<form method=post action=/api/v1/outputs/{latest['oid']}/open-folder><button>Open folder</button></form></div>
<p class="small muted" style="margin-top:8px">Result file: <span class=mono>{e(latest['opath'])}</span></p>""" if latest else \
        f'<div class=compare><img src=/api/v1/assets/{a["id"]}/image alt="{e(a["rel_path"])}" width={a["width"]} height={a["height"]}></div><p class=muted style="margin-top:12px">No result yet. Queue a tool from the library, or paint an object-removal mask below.</p>'
    history = "".join(f"""<div class=item><div class=head><span><span class="dot {r['status']}" style="display:inline-block"></span>
 <b>{e(plain(r['recipe']))}</b> · {e(r['status'])} · {e(r.get('routing_reason') or r['engine'])}{' · '+str(r['seconds'])+'s' if r['seconds'] is not None else ''}</span>
 {'<span class=muted small>'+str(r['ow'])+'×'+str(r['oh'])+'</span>' if r['oid'] else ''}</div>
<details><summary>Detail for run {r['id']}</summary><div class=log>{e(r['error'] or 'No errors. Attempts: '+str(r['attempts'])+'. Queued '+str(r['queued_at'])+'.')}</div></details></div>"""
        for r in runs) or '<p class=muted>Nothing has run on this image yet.</p>'
    body = f"""{msg(error,notice)}<div class=top><div><p class="small muted"><a class=crumb href="/?project={a['project_id']}">{e(a['pname'])}</a> /</p>
<h1>{e(a['rel_path'])}</h1><p class=muted>Original {a['width']}×{a['height']} · {round(a['bytes']/1024)} KB · sha256 {a['sha256'][:12]}… · never modified</p></div>
<a class=btn href=/assets/{a['id']}/mask>Paint object-removal mask</a></div>
<section>{viewer}</section>
<section><h2 style="margin-bottom:16px">QA numbers</h2><div class=stats>{stats}</div></section>
<section><h2 style="margin-bottom:16px">Runs</h2>{history}</section>"""
    return shell(store, a["rel_path"], body, "library", a["project_id"])

def mask_page(store, asset_id):
    a = store.one("SELECT * FROM assets WHERE id=?", (asset_id,))
    if not a: return shell(store, "Not found", '<div class=empty><h2>Image not found</h2></div>')
    body = f"""<div class=top><div><h1>Object removal</h1>
<p class=muted>{e(a['rel_path'])} — paint over what should disappear. {e(TOOL_STATUS['object-remove'])}.</p></div>
<a class=btn href=/assets/{a['id']}>Back to compare</a></div>
<div class=row style="margin-bottom:16px" role=toolbar aria-label="Mask tools">
<button data-tool=brush class=primary>Brush</button><button data-tool=erase>Erase</button>
<button data-undo>Undo</button><button data-clear>Clear</button>
<label>Brush size<input data-size type=range min=6 max=140 value=46></label>
<label>Zoom<select data-mzoom><option value=1>Fit</option><option value=1.5>150%</option><option value=2.5>250%</option></select></label>
<label>Replace with (optional)<input data-prompt placeholder="leave empty to just remove"></label>
<button class=primary data-submit>Queue removal</button></div>
<p class="small muted" data-mask-msg aria-live=polite style="margin-bottom:8px">Paint a mask to enable a good result; the amber paint is the mask, not the final image.</p>
<div style="overflow:auto;border:1px solid var(--color-border);border-radius:14px;background:#080808">
<div data-stage style="position:relative;line-height:0">
<img src=/api/v1/assets/{a['id']}/image alt="{e(a['rel_path'])}" width={a['width']} height={a['height']} draggable=false style="width:100%;height:auto;user-select:none;-webkit-user-drag:none">
<canvas width={a['width']} height={a['height']} style="position:absolute;inset:0;width:100%;height:100%;cursor:crosshair;touch-action:none;opacity:.72"></canvas>
</div></div>
<script>
const c=document.querySelector('canvas'),x=c.getContext('2d');let tool='brush',down=false,last=null,undo=[];
const snap=()=>{{undo.push(c.toDataURL());if(undo.length>25)undo.shift()}};
function pos(e){{const r=c.getBoundingClientRect();return[(e.clientX-r.left)/r.width*c.width,(e.clientY-r.top)/r.height*c.height]}}
function draw(e){{const[p,q]=pos(e);x.globalCompositeOperation=tool==='erase'?'destination-out':'source-over';
x.strokeStyle='#e9b44c';x.fillStyle='#e9b44c';x.lineWidth=+document.querySelector('[data-size]').value;x.lineCap='round';
if(last){{x.beginPath();x.moveTo(...last);x.lineTo(p,q);x.stroke()}}else{{x.beginPath();x.arc(p,q,x.lineWidth/2,0,7);x.fill()}}last=[p,q]}}
c.addEventListener('pointerdown',e=>{{e.preventDefault();snap();down=true;last=null;draw(e)}});
addEventListener('pointermove',e=>down&&draw(e));addEventListener('pointerup',()=>{{down=false;last=null}});
document.querySelectorAll('[data-tool]').forEach(b=>b.onclick=()=>{{tool=b.dataset.tool;
document.querySelectorAll('[data-tool]').forEach(o=>o.classList.toggle('primary',o===b))}});
document.querySelector('[data-clear]').onclick=()=>{{snap();x.clearRect(0,0,c.width,c.height)}};
document.querySelector('[data-undo]').onclick=()=>{{const d=undo.pop();if(!d)return;const i=new Image();
i.onload=()=>{{x.globalCompositeOperation='source-over';x.clearRect(0,0,c.width,c.height);x.drawImage(i,0,0)}};i.src=d}};
document.querySelector('[data-mzoom]').onchange=e=>document.querySelector('[data-stage]').style.width=(e.target.value*100)+'%';
document.querySelector('[data-submit]').onclick=async()=>{{
 const m=document.createElement('canvas');m.width=c.width;m.height=c.height;const mx=m.getContext('2d');
 mx.fillStyle='#000';mx.fillRect(0,0,m.width,m.height);
 const t=document.createElement('canvas');t.width=c.width;t.height=c.height;const tx=t.getContext('2d');
 tx.drawImage(c,0,0);tx.globalCompositeOperation='source-in';tx.fillStyle='#fff';tx.fillRect(0,0,t.width,t.height);
 mx.drawImage(t,0,0);
 const blob=await new Promise(r=>m.toBlob(r,'image/png'));const fd=new FormData();
 fd.append('mask',blob,'mask.png');fd.append('prompt',document.querySelector('[data-prompt]').value);
 const csrf=(document.cookie.match(/(?:^|; )alt_csrf=([^;]*)/)||[])[1]||'';
 const r=await fetch('/api/v1/assets/{a['id']}/object-remove',{{method:'POST',body:fd,headers:{{'X-CSRF':csrf}}}});
 if(r.ok)location.href='/queue';else document.querySelector('[data-mask-msg]').textContent='Failed: '+(await r.text()).slice(0,200);}};
</script>"""
    return shell(store, "Object removal", body, "library", a["project_id"])

def queue_page(store, error="", notice=""):
    st = store.status()
    runs = store.q("""SELECT r.*,rc.name recipe,a.rel_path,a.id aid,p.name pname FROM runs r
        JOIN recipes rc ON rc.id=r.recipe_id JOIN assets a ON a.id=r.asset_id
        JOIN projects p ON p.id=a.project_id ORDER BY CASE r.status WHEN 'running' THEN 0
        WHEN 'queued' THEN 1 WHEN 'failed' THEN 2 ELSE 3 END,r.id DESC LIMIT 200""")
    def actions(r):
        out = ""
        if r["status"] in ("failed", "cancelled"):
            out += f'<form method=post action=/api/v1/runs/{r["id"]}/retry><button>Retry</button></form>'
        if r["status"] == "queued":
            out += f'<form method=post action=/api/v1/runs/{r["id"]}/cancel><button>Cancel</button></form>'
        return f'<span class=row>{out}<a class=btn href=/assets/{r["aid"]}>Compare</a></span>'
    items = "".join(f"""<div class=item><div class=head>
<span style="display:flex;gap:12px;align-items:center"><img class=qthumb src=/thumb/{r['aid']} alt="" loading=lazy><span><span class="dot {r['status']}" style="display:inline-block"></span> <b>{e(r['rel_path'])}</b><br>
<span class="small muted">{e(r['pname'])} · {e(plain(r['recipe']))} · {e(r['engine'])} · {e(r['status'])}
{' · '+str(r['seconds'])+'s' if r['seconds'] is not None else ''}{' · chained after run '+str(r['parent_run_id']) if r['parent_run_id'] else ''}{'<br><b>'+e(r['routing_reason'])+'</b>' if r.get('routing_reason') else ''}{' · submitted by '+e(r['submitted_by']) if r.get('submitted_by') else ''}</span></span></span>
{actions(r)}</div>
<details {'open' if r['status']=='failed' else ''}><summary>Detail &amp; log for run {r['id']}</summary>
<div class=log>{e(r['error'] or 'Attempts: '+str(r['attempts'])+chr(10)+'Queued: '+str(r['queued_at'])+chr(10)+'Idempotency: '+r['idempotency_key'][:16]+'… (finished work is never redone)')}</div>
</details></div>""" for r in runs)
    busy = st['runs'].get('queued',0) or st['runs'].get('running',0)
    body = f"""{msg(error,notice)}<div data-live></div><div class=top><div><h1>Queue</h1>
<p class=muted>{'Paused — nothing new will start.' if st['paused'] else 'Running on demand. Crash or restart simply resumes.'}
{(' Measured '+rate_text(st['measured_seconds_per_image'])+' per image.' if st['paused'] and st['measured_seconds_per_image'] else
  ' Measured '+rate_text(st['measured_seconds_per_image'])+' per image, about '+eta_text(st['eta_seconds'])+' left — safe to walk away.' if st['eta_seconds'] else '')}</p></div>
<div class=row>
{('<form method=post action=/api/v1/queue/resume><button class=primary>Resume queue</button></form>' if st['paused']
  else f"<span class=pill>{'Running by itself' if busy else 'Idle — starts by itself'}</span>" + '<form method=post action=/api/v1/queue/pause><button>Pause</button></form>')}</div></div>
<div class=stats style="margin-bottom:24px">{''.join(f'<div class=stat><b>{st["runs"].get(s,0)}</b><span>{s}</span></div>' for s in ('queued','running','done','failed','cancelled'))}</div>
{items or '<div class=empty><h2>Queue is empty</h2><p>Pick a tool in the library and queue some images.</p></div>'}"""
    return shell(store, "Queue", body, "queue")

def qa_page(store):
    rows = store.q("""SELECT a.rel_path,a.id aid,rc.name recipe,o.id oid,
        MAX(CASE WHEN q.metric='mean_delta' THEN q.value END) md,
        MAX(CASE WHEN q.metric='mean_shift' THEN q.value END) ms,
        MAX(CASE WHEN q.metric='psnr' THEN q.value END) psnr,
        MAX(CASE WHEN q.metric='unchanged_pct' THEN q.value END) un, MAX(q.verdict) verdict
        FROM outputs o JOIN runs r ON r.id=o.run_id JOIN assets a ON a.id=r.asset_id
        JOIN recipes rc ON rc.id=r.recipe_id LEFT JOIN qa q ON q.output_id=o.id
        GROUP BY o.id ORDER BY (MAX(q.verdict)='flag') DESC,o.id DESC LIMIT 300""")
    flagged = [r for r in rows if r["verdict"] == "flag"]
    from . import qa as qa_mod
    seq = store.q("""SELECT o.path,a.rel_path FROM outputs o JOIN runs r ON r.id=o.run_id
        JOIN assets a ON a.id=r.asset_id WHERE r.status='done' ORDER BY a.project_id,a.rel_path""")
    jumps = qa_mod.flicker([x["path"] for x in seq]) if len(seq) > 1 else []
    flicker_html = ('<section class=panel><h2>Consecutive-frame flicker</h2><div class=log>' +
        e(chr(10).join(f"{seq[j['index']]['rel_path']}: brightness jump {j['jump']}" for j in jumps)
          or "No brightness jumps over the threshold.") + '</div></section>')
    def verdict(r):
        if r['verdict'] == 'flag': return 'failed', 'check this one'
        if r['md'] is None: return '', 'not measured'
        return 'done', 'looks ok'
    trs = "".join(f"""<tr><td><a href=/assets/{r['aid']} style='display:flex;gap:12px;align-items:center'><img class=qthumb src=/thumb/{r['aid']} alt='' loading=lazy>{e(r['rel_path'])}</a></td><td>{e(plain(r['recipe']))}</td>
<td>{e(r['md'] if r['md'] is not None else '—')}</td><td>{e(r['ms'] if r['ms'] is not None else '—')}</td>
<td>{e(r['psnr'] if r['psnr'] is not None else '—')}</td><td>{e(r['un'] if r['un'] is not None else '—')}</td>
<td><span class="dot {verdict(r)[0]}" style="display:inline-block"></span> {verdict(r)[1]}</td></tr>""" for r in rows)
    body = f"""<div class=top><div><h1>QA</h1><p class=muted>Outliers first, so thousands of frames become a short list.
Brightness shift catches relighting; unchanged % catches drift. Rows with no numbers were not measured, and say so.</p></div>
<span class=pill>Flagged <b>{len(flagged)}</b> / {len(rows)}</span></div>
{'<section class="panel scroll"><table><thead><tr><th>Image</th><th>Tool</th><th>Average change</th><th>Brightness shift</th><th>Closeness</th><th>Unchanged %</th><th>Verdict</th></tr></thead><tbody>'+trs+'</tbody></table></section>' if rows else '<div class=empty><h2>No results to check yet</h2><p>Run a tool and QA numbers land here automatically.</p></div>'}{flicker_html if rows else ''}"""
    return shell(store, "QA", body, "qa")

def duplicates_page(store, groups, project_id=None):
    blocks = ""
    for i, g in enumerate(groups, 1):
        cards = "".join(f"""<article class=card><a href=/assets/{a['id']}><img src=/thumb/{a['id']} alt="{e(a['rel_path'])}" width=380 height=238>
<span class=meta><span class=name title="{e(a['rel_path'])}">{e(a['rel_path'])}</span><span class="small muted">{a['width']}×{a['height']} · difference {d}</span></span></a></article>"""
                        for a, d in g)
        blocks += f'<section><h2 style="margin-bottom:12px">Group {i} <span class=muted>({len(g)} near-duplicates)</span></h2><div class=grid>{cards}</div></section>'
    body = f"""<div class=top><div><h1>Near-duplicates</h1>
<p class=muted>Images that look almost the same, grouped for your review. Difference 0 means they look identical. Nothing is ever deleted automatically.</p></div></div>
{blocks or '<div class=empty><h2>No near-duplicates found</h2><p>Every image here looks distinct at this threshold.</p></div>'}"""
    return shell(store, "Duplicates", body, "duplicates", project_id)

def settings_page(store, health):
    st = store.status()
    storage = store.q("""SELECT p.name,COUNT(DISTINCT a.id) assets,COALESCE(SUM(o.bytes),0) obytes
        FROM projects p LEFT JOIN assets a ON a.project_id=p.id
        LEFT JOIN runs r ON r.asset_id=a.id LEFT JOIN outputs o ON o.run_id=r.id GROUP BY p.id""")
    events = store.q("SELECT * FROM events ORDER BY id DESC LIMIT 25")
    tools = "".join(f"<tr><td>{e(plain(k))}</td><td>{e(v)}</td></tr>" for k, v in TOOL_STATUS.items())
    body = f"""<div class=top><div><h1>Settings / GPU</h1>
<p class=muted>On demand, 127.0.0.1 only, no login, no autostart. Port and paths live in local config, never in code.</p></div>
<span class=pill>Engine <b>{e(store.cfg.get('engine','mock'))}</b></span></div>
<section class=panel><h2>Routing</h2><p style="margin-top:8px">Current mode: <b>{e(routing.global_mode(store))}</b> — change it with the switch at the top of any page (one source of truth, saved). Auto tries this machine first and only overflows allowed, eligible projects. {e(kaggle_note(store))}</p></section>
<section class=panel><h2>Engine status</h2>
<p style="margin-top:8px">{'Working' if health.get('ok') else 'Not answering'} — {e(health.get('detail') or health.get('engine',''))}</p>
<details><summary>Advanced: raw engine detail</summary><div class=log>{e(json.dumps(health, indent=2))}</div></details>
<p class="small muted" style="margin-top:12px">Mock is deterministic Pillow work with no AI model. Local GPU paths are
code-complete but untested until the spike script runs on the target machine — no speed or quality claim before that.</p></section>
<section class="panel scroll"><h2 style="margin-bottom:12px">Tool status, honestly</h2>
<table><thead><tr><th>Tool</th><th>Status</th></tr></thead><tbody>{tools}
<tr><td>Near-duplicates / contact sheets</td><td>Working (CPU)</td></tr>
<tr><td>Video</td><td>Later, docs only</td></tr></tbody></table></section>
<section class="panel scroll"><h2 style="margin-bottom:12px">Storage</h2>
<table><thead><tr><th>Project</th><th>Images</th><th>Outputs</th></tr></thead><tbody>
{''.join(f"<tr><td>{e(r['name'])}</td><td>{r['assets']}</td><td>{round(r['obytes']/1048576,2)} MB</td></tr>" for r in storage) or '<tr><td colspan=3 class=muted>No projects yet</td></tr>'}
</tbody></table><p class="small muted" style="margin-top:12px">Format policy: PNG keepers by default; native 4K is opt-in per run because it multiplies storage. WebP via Convert.</p></section>
<section class=panel><h2>Recent events</h2><div class=log>{e(chr(10).join(f"{r['ts']}  {r['kind']}: {r['message']}" for r in events) or 'No events yet.')}</div></section>"""
    return shell(store, "Settings", body, "settings")
