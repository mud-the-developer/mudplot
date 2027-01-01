/* Shared native-preview handle interaction for the Python and Rust editors. */
(function () {
  "use strict";
  function scaleInverse(f, lo, hi, scale = "linear") {
    if (scale === "log") return Math.pow(10, Math.log10(lo) + f * (Math.log10(hi) - Math.log10(lo)));
    if (scale === "linear") return lo + f * (hi - lo);
    throw new Error("Data-anchor dragging is unsupported for scale " + scale);
  }
  let state = null;
  let generation = 0;
  const clamp = v => Math.min(1, Math.max(0, v));
  function wire(handle) {
    if (handle.dataset.wired) return;
    handle.dataset.wired = "1";
    const wrap = handle.closest(".preview-wrap");
    const image = wrap.querySelector("img");
    const ready = () => handle.isConnected && image.complete && image.naturalWidth > 0 && !wrap.dataset.busy;
    const bbox = handle.dataset.bbox ? JSON.parse(handle.dataset.bbox) : [0, 0, 1, 1];
    const xlim = handle.dataset.xlim ? JSON.parse(handle.dataset.xlim) : null;
    const ylim = handle.dataset.ylim ? JSON.parse(handle.dataset.ylim) : null;
    let current = [Number(handle.dataset.imgx), Number(handle.dataset.imgy)];
    let pending = null;
    let activePointer = null;
    let queuedKeyboard = false;
    let dragOrigin = null;
    function value() {
      const p = [(current[0] - bbox[0]) / (bbox[2] - bbox[0]), (current[1] - bbox[1]) / (bbox[3] - bbox[1])];
      return handle.dataset.data === "1" ? [scaleInverse(p[0], xlim[0], xlim[1], handle.dataset.xscale), scaleInverse(p[1], ylim[0], ylim[1], handle.dataset.yscale)] : p;
    }
    function place() {
      handle.style.left = (current[0] * 100) + "%";
      handle.style.top = ((1 - current[1]) * 100) + "%";
    }
    function post() {
      clearTimeout(pending);
      pending = null;
      if (activePointer !== null || !ready() || handle.disabled) return;
      const p = value();
      if (!p.every(Number.isFinite)) return;
      const values = {x: p[0], y: p[1]};
      Object.keys(handle.dataset).filter(k => k.startsWith("field")).forEach(k => {
        const [name, val] = handle.dataset[k].split("="); values[name] = val;
      });
      wrap.dataset.busy = "1";
      queuedKeyboard = false;
      htmx.ajax("POST", handle.dataset.postUrl, {source: handle, target: wrap.dataset.target || "#app-body", values, swap: wrap.dataset.target ? "outerHTML focus-scroll:false" : "innerHTML focus-scroll:false"}).finally(() => { delete wrap.dataset.busy; });
    }
    handle.addEventListener("pointerdown", ev => {
      if (!ev.isPrimary || activePointer !== null || !ready() || ev.button !== 0) return;
      activePointer = ev.pointerId;
      const pointerId = ev.pointerId;
      ev.preventDefault();
      handle.focus();
      clearTimeout(pending); pending = null;
      const rect = image.getBoundingClientRect();
      const start = [ev.clientX, ev.clientY];
      const original = current.slice();
      dragOrigin = original;
      let moved = false;
      handle.setPointerCapture(ev.pointerId);
      function move(e) {
        if (e.pointerId !== pointerId) return;
        moved = moved || Math.abs(e.clientX - start[0]) + Math.abs(e.clientY - start[1]) > 2;
        if (!moved) return;
        current = [clamp(original[0] + (e.clientX - start[0]) / rect.width), clamp(original[1] - (e.clientY - start[1]) / rect.height)];
        place();
      }
      function finish(e) {
        if (e.pointerId !== pointerId) return;
        activePointer = null;
        dragOrigin = null;
        handle.removeEventListener("pointermove", move);
        handle.removeEventListener("pointerup", finish);
        handle.removeEventListener("pointercancel", cancel);
        if (handle.hasPointerCapture(e.pointerId)) handle.releasePointerCapture(e.pointerId);
        if (moved || queuedKeyboard) post();
      }
      function cancel(e) {
        if (e.pointerId !== pointerId) return;
        current = original; moved = false; place(); finish(e);
      }
      handle.addEventListener("pointermove", move); handle.addEventListener("pointerup", finish); handle.addEventListener("pointercancel", cancel);
    });
    handle.addEventListener("keydown", ev => {
      const directions = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1]};
      const d = directions[ev.key];
      if (!d || !ready()) return;
      ev.preventDefault();
      const step = ev.shiftKey ? 0.06 : 0.02;
      const previous = current;
      current = [clamp(current[0] + d[0] * step), clamp(current[1] + d[1] * step)]; place();
      if (dragOrigin) {
        dragOrigin[0] += current[0] - previous[0];
        dragOrigin[1] += current[1] - previous[1];
      }
      queuedKeyboard = true;
      clearTimeout(pending);
      pending = setTimeout(post, 180);
    });
    const loaded = () => { handle.disabled = !ready(); };
    image.addEventListener("load", loaded, {once: true}); image.addEventListener("error", loaded, {once: true}); loaded();
  }
  function bind() {
    document.querySelectorAll(".preview-wrap[data-layout]").forEach(wrap => {
      if (wrap.dataset.built) return;
      wrap.dataset.built = "1";
      const image = wrap.querySelector("img");
      const layout = JSON.parse(wrap.dataset.layout);
      const status = wrap.parentElement.querySelector(".preview-status");
      if (status) {
        const report = () => {
          status.textContent = image.naturalWidth > 0 ? (layout?.data_drag_reason || "") :
            "Preview changed or failed to load. Reload to use current handles.";
        };
        image.addEventListener("load", report, {once: true});
        image.addEventListener("error", report, {once: true});
        if (image.complete) report();
      }
      if (!layout || !layout.handles) return;
      layout.handles.forEach(h => {
        const b = document.createElement("button");
        b.type = "button"; b.className = "drag-handle " + h.kind;
        b.dataset.handleId = h.kind + ":" + (h.layer_index ?? "") + ":" + (h.panel_id ?? h.panel);
        b.dataset.imgx = h.imgx; b.dataset.imgy = h.imgy;
        b.dataset.space = h.kind === "legend" ? "figure" : "axes";
        b.dataset.bbox = JSON.stringify(h.bbox || (h.kind === "legend" ? layout.figure_bbox : layout.panel_bbox));
        b.dataset.postUrl = "/control/move";
        const fields = {kind: h.kind, panel: h.panel, revision: inspector().dataset.revision};
        if (h.layer_index !== null) fields.layer_index = h.layer_index;
        Object.entries(fields).forEach(([k, v], i) => { b.dataset["field" + i] = k + "=" + v; });
        if (h.kind === "layer-at") {
          b.dataset.data = "1"; b.dataset.xlim = JSON.stringify(h.xlim); b.dataset.ylim = JSON.stringify(h.ylim); b.dataset.xscale = h.xscale; b.dataset.yscale = h.yscale;
        }
        b.setAttribute("aria-label", "Move " + (h.label || h.kind) + "; drag or use arrow keys (Shift: larger step)");
        b.title = b.getAttribute("aria-label"); b.textContent = h.kind === "title" ? "T" : h.kind === "legend" ? "✥" : "●";
        b.style.left = (h.imgx * 100) + "%"; b.style.top = ((1 - h.imgy) * 100) + "%";
        wrap.appendChild(b);
      });
    });
    document.querySelectorAll(".drag-handle").forEach(wire);
  }
  const root = () => document.querySelector("#app-body, #app");
  // The server refuses larger requests without reading them.
  const MAX_BODY = 16 * 1024 * 1024;
  const KEPT = "Nothing was changed, and what you typed is still here.";
  function report(text) {
    const old = root().querySelector(":scope > .error");
    const box = document.createElement("div");
    box.className = "error"; box.setAttribute("role", "alert"); box.textContent = text;
    // Text set aside inside the old message is the only copy of it.
    box.append(...(old?.querySelectorAll(".notice") ?? []));
    old?.remove();
    root().prepend(box);
  }
  function tooLarge(bytes) {
    return "This is " + (bytes / 1048576).toFixed(1) + " MB, and the editor accepts at most 16 MB. " + KEPT +
      " Use fewer points or columns, or edit this file with Python or the mudplot command.";
  }

  /* An action replaces every form, so keep the text that is not applied yet.
     A draft remembers what it was typed against: the figure, panel and layer, the
     applied value, and the clock of a date. If one of them is gone or changed, the
     draft is shown beside the forms instead of landing somewhere else. */
  const drafts = new Map();
  const inspector = () => document.querySelector(".inspector");
  const figure = () => inspector().dataset.revision;
  const sameDocument = revision => figure().split(".")[0] === revision.split(".")[0];
  // A panel without a name is known by its place alone, and only until it has one.
  const panels = () => JSON.parse(inspector().dataset.panels).map((id, i) => id === null ? "at " + i : "id " + id);
  const isPanel = input => /^(origin_)?panel$/.test(input.name);
  const activePanel = () => panels()[inspector().dataset.panel];
  const scope = form => [...form.querySelectorAll("input[type=hidden]")].some(isPanel) ? activePanel() : null;
  const isCheck = field => field.type === "checkbox";
  const shown = field => isCheck(field) ? String(field.checked) : field.value;
  function applied(field) {
    if (field.dataset.applied !== undefined) return field.dataset.applied;
    if (isCheck(field)) return String(field.defaultChecked);
    if (field.tagName !== "SELECT") return field.defaultValue;
    const options = [...field.options];
    return (options.filter(o => o.defaultSelected).pop() || options.find(o => !o.disabled))?.value ?? "";
  }
  // Where a form sits; the same before and after its own values were applied.
  function slot(form) {
    const fixed = [...form.querySelectorAll("input[type=hidden]")].filter(i => !/revision|generation/.test(i.name));
    return [form.getAttribute("hx-post"), ...fixed.map(i => i.name + "=" + (isPanel(i) ? activePanel() : i.value)),
      form.querySelector("button[type=submit]")?.textContent.trim()].join("|");
  }
  const formKey = form => form.dataset.draft ? (scope(form) ?? "") + "|" + form.dataset.draft : slot(form);
  const fieldKey = field => formKey(field.form) + "#" + (field.dataset.draft || field.name);
  // These forms make something new, so a changed figure does not change them.
  const makesNew = form => /^(add |open$)/.test(form.dataset.draft);
  // These belong to no figure: one to open, and the bibliography of the paper.
  const isFree = key => /^\|(open|preflight)#/.test(key);
  const keepsText = form => form.matches("[hx-post], [data-draft]");
  // Consent to remove panels is given anew for every figure.
  const typed = () => [...root().querySelectorAll("form :is(input, select, textarea)[name]")]
    .filter(field => keepsText(field.form) && !["hidden", "file"].includes(field.type) && !field.closest(".grid-loss"));
  const mark = field => field.classList.toggle("unapplied", shown(field) !== applied(field));
  const title = field => field.getAttribute("aria-label") ||
    [...field.labels[0]?.childNodes ?? []].filter(node => node.nodeType === Node.TEXT_NODE).map(node => node.data).join("").trim() ||
    field.name;
  const words = field => isCheck(field) ? (field.checked ? "on" : "off") :
    field.tagName === "SELECT" ? field.selectedOptions[0]?.textContent.trim() : field.value;
  function collect(sent) {
    const names = panels();
    typed().forEach(field => {
      const key = fieldKey(field), value = shown(field), base = applied(field);
      // Typed after the form was sent, so the reply does not cover it.
      const later = sent.has(key) && sent.get(key) !== value;
      if (value === base && !later) { drafts.delete(key); return; }
      const target = field.name === "panel" ? names[value] : undefined;
      drafts.set(key, {base, value, later, target, panel: scope(field.form), clock: field.dataset.clock,
        title: title(field), words: words(field)});
    });
  }
  function restore(request, failed, before) {
    const aside = [], names = panels(), active = activePanel();
    const drop = key => { aside.push(drafts.get(key)); drafts.delete(key); };
    const own = [...drafts].filter(([key]) => request.form && key.startsWith(request.form + "#"));
    // A rejected layer that cannot be bound again is shown read-only by the server.
    if (!failed || document.querySelector(".rejected-layer-draft"))
      own.filter(([, draft]) => !draft.later).forEach(([key]) => drafts.delete(key));
    if (!sameDocument(before)) [...drafts.keys()].filter(key => !isFree(key)).forEach(drop);
    // The applied values can be what names the form, such as a layer's label.
    const now = !failed && [...root().querySelectorAll("form")].find(form => slot(form) === request.slot);
    if (now) {
      const key = formKey(now);
      own.filter(([old, draft]) => draft.later && drafts.delete(old))
        .forEach(([old, draft]) => drafts.set(key + old.slice(request.form.length), draft));
      if (state.field?.startsWith(request.form + "#")) state.field = key + state.field.slice(request.form.length);
    }
    // A number that now means another panel takes the rest of its form with it.
    [...drafts].filter(([, draft]) => draft.target && draft.target !== names[draft.value]).forEach(([moved]) => {
      const form = moved.slice(0, moved.lastIndexOf("#") + 1);
      [...drafts.keys()].filter(key => key.startsWith(form)).forEach(drop);
    });
    // Only this reply can establish a new base for typing during its request.
    const seen = new Set();
    typed().forEach(field => {
      const key = fieldKey(field), draft = drafts.get(key), fresh = makesNew(field.form);
      seen.add(key);
      if (!draft) return;
      // A rejected form shows what was sent, which is not what is applied.
      if (failed && request.values.get(key) === applied(field) && (fresh || figure() === before)) field.dataset.applied = draft.base;
      const fits = applied(field) === draft.base || fresh || draft.later && now && field.form === now;
      if (fits && field.dataset.clock === draft.clock) {
        if (isCheck(field)) field.checked = draft.value === "true"; else field.value = draft.value;
      }
      if (shown(field) !== draft.value) {
        if (field.tagName === "SELECT") field.value = applied(field);
        drop(key);
      } else if (applied(field) === draft.value) drafts.delete(key);
      mark(field);
    });
    for (const draft of drafts.values()) draft.later = false;
    [...drafts].filter(([key, {panel}]) => !seen.has(key) && (panel === null || panel === active || !names.includes(panel)))
      .forEach(([key]) => drop(key));
    if (!aside.length) return;
    const box = document.createElement("div");
    box.className = "notice"; box.setAttribute("role", "status");
    box.append("The figure changed where you were typing. Your text was not applied; copy what you still need.");
    aside.forEach(draft => {
      const label = document.createElement("label"), area = document.createElement("textarea");
      label.append("Not applied: " + draft.title, area);
      area.readOnly = true; area.value = draft.words; box.append(label);
    });
    const error = root().querySelector(":scope > .error");
    if (error) error.append(box); else root().prepend(box);
  }

  /* Names the panels a smaller grid would drop, before it is applied. */
  function gridLoss(form) {
    const box = form.querySelector(".grid-loss");
    if (!box) return;
    const slots = Number(form.elements.rows.value) * Number(form.elements.cols.value);
    const lost = slots > 0 ? JSON.parse(box.dataset.panels).slice(slots).filter(p => !p.empty).map(p => p.name) : [];
    box.hidden = !lost.length;
    const consent = box.querySelector("input"), names = lost.join(", ");
    // Consent covers only the panels that were named when it was given.
    if (consent.value !== names) consent.checked = false;
    consent.value = names;
    box.querySelector("span").textContent = "Remove " + names;
  }
  function swatch(text) {
    const picker = text.parentElement.querySelector("input[type=color]");
    if (picker && /^#[0-9a-f]{6}$/i.test(text.value)) picker.value = text.value;
    picker?.classList.toggle("automatic", !text.value);
  }
  function refreshForms() {
    document.querySelectorAll("form:has(.grid-loss)").forEach(gridLoss);
    document.querySelectorAll("input.color-text").forEach(swatch);
  }
  document.body.addEventListener("input", ev => {
    const field = ev.target;
    if (field.type === "color") {
      const text = field.parentElement.querySelector(".color-text");
      text.value = field.value;
      text.dispatchEvent(new Event("input", {bubbles: true}));
      return;
    }
    if (!field.name || !field.form || !keepsText(field.form)) return;
    mark(field);
    if (field.classList.contains("color-text")) swatch(field);
    gridLoss(field.form);
  });
  // Enter applies a one-line text as before; Shift+Enter starts a new line. The
  // Enter that ends Korean or Japanese input belongs to the input method.
  document.body.addEventListener("keydown", ev => {
    if (ev.key !== "Enter" || ev.shiftKey || ev.isComposing || ev.keyCode === 229) return;
    if (!ev.target.matches("textarea.line")) return;
    ev.preventDefault();
    ev.target.form.requestSubmit();
  });

  const order = new WeakMap();
  let sent = 0, newest = 0;
  document.body.addEventListener("htmx:configRequest", ev => {
    const values = Object.values(ev.detail.parameters).map(String);
    const sum = measure => values.reduce((total, value) => total + measure(value).length, 0);
    // Encoding makes at most nine bytes of one letter, so most requests need no count.
    if (sum(value => value) * 9 <= MAX_BODY) return;
    const bytes = sum(encodeURIComponent);
    if (bytes > MAX_BODY) { ev.preventDefault(); report(tooLarge(bytes)); }
  });
  document.body.addEventListener("htmx:beforeRequest", ev => {
    const form = ev.detail.requestConfig?.elt?.closest?.("form");
    const request = {turn: ++sent, path: ev.detail.requestConfig?.path || "", form: "", slot: "", values: new Map()};
    if (form) {
      request.form = formKey(form);
      request.slot = slot(form);
      typed().filter(field => field.form === form).forEach(field => request.values.set(fieldKey(field), shown(field)));
    }
    order.set(ev.detail.xhr, request);
  });
  document.body.addEventListener("htmx:sendError", () => report("The editor did not answer; it may have stopped. " + KEPT +
    " Copy what you need, start the editor again in the terminal, reload this page and open your saved figure."));
  document.body.addEventListener("htmx:responseError", ev => {
    const xhr = ev.detail.xhr;
    const plain = /^text\/plain/.test(xhr.getResponseHeader("Content-Type") || "");
    const reason = (plain && xhr.responseText.trim()) || xhr.statusText || "error " + xhr.status;
    report("Not applied: " + reason.replace(/\.$/, "") + ". " + KEPT);
  });
  document.body.addEventListener("htmx:beforeSwap", ev => {
    if (ev.detail.xhr.status >= 400) return;
    const next = Number(ev.detail.xhr.getResponseHeader("X-Mudplot-View-Generation"));
    const request = order.get(ev.detail.xhr), {turn} = request;
    // A late reply to an older request is dropped. A lower number in the newest
    // reply means that the editor was started again.
    if (next > 0 && next < generation && turn < newest) { ev.detail.shouldSwap = false; return; }
    generation = next || generation;
    newest = Math.max(newest, turn);
    collect(request.values);
    const open = {};
    document.querySelectorAll("details").forEach((d, i) => { open[d.dataset.key || i] = d.open; });
    const active = document.activeElement;
    // Disabling controls blurs the active handle; HTMX retains the exact request source.
    const source = ev.detail.requestConfig?.elt;
    const field = active?.form && active.name ? fieldKey(active) : null;
    const caret = field && active.selectionStart !== undefined ? [active.selectionStart, active.selectionEnd] : null;
    state = {open, request, figure: figure(), field, caret, handle: source?.dataset?.handleId || active?.dataset?.handleId, scroll: inspector()?.scrollTop || 0};
  });
  // At once, not after settling: a key pressed in between would be lost.
  document.body.addEventListener("htmx:afterSwap", () => {
    bind();
    if (!state) return;
    restore(state.request, root().querySelector(":scope > .error") !== null, state.figure);
    refreshForms();
    document.querySelectorAll("details").forEach((d, i) => { if ((d.dataset.key || i) in state.open) d.open = state.open[d.dataset.key || i]; });
    const typing = state.field && typed().find(field => fieldKey(field) === state.field);
    if (typing) {
      typing.focus({preventScroll: true});
      if (state.caret?.[0] != null) typing.setSelectionRange(...state.caret);
    }
    if (inspector()) inspector().scrollTop = state.scroll;
    if (state.handle) document.querySelectorAll(".drag-handle").forEach(h => {
      if (h.dataset.handleId !== state.handle) return;
      const focus = () => { if (h.isConnected) h.focus({preventScroll: true}); };
      if (h.disabled) h.closest(".preview-wrap").querySelector("img").addEventListener("load", focus, {once: true});
      else focus();
    });
    state = null;
  });
  // Settling gives elements with an id the classes the server sent.
  document.body.addEventListener("htmx:afterSettle", () => typed().forEach(mark));
  document.body.addEventListener("change", ev => {
    const input = ev.target;
    if (input.id === "paper-style") {
      const description = input.selectedOptions[0].dataset.description;
      document.getElementById("style-description").textContent = description + ".";
      return;
    }
    if (input.name === "layer_type") {
      // Show the columns a type needs, unless the fields were edited already.
      const box = input.form.querySelector("textarea[data-sample]");
      const samples = [box?.dataset.sample, ...[...input.options].map(option => option.dataset.template)];
      if (!box || !samples.includes(box.value)) return;
      box.value = input.selectedOptions[0].dataset.template || box.dataset.sample;
      return;
    }
    if (input.id !== "spec-file" || !input.files.length) return;
    const file = input.files[0];
    if (file.size > MAX_BODY) { input.value = ""; report(tooLarge(file.size)); return; }
    const reader = new FileReader();
    reader.onerror = () => report("The file " + file.name + " could not be read. " + KEPT);
    reader.onload = () => {
      const box = document.getElementById("spec-json");
      if (box) { box.value = reader.result; mark(box); }
    };
    reader.readAsText(file);
  });
  bind();
  refreshForms();
  // The locate POST returned the live editor. Refresh should GET that editor,
  // not resubmit the old report's coordinates.
  if (location.pathname === "/preflight/locate" && document.querySelector("[autofocus]")) {
    history.replaceState(null, "", "/");
  }
})();
