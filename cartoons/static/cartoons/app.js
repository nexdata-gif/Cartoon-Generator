// Small helpers around the HTMX chat. No framework.
(function () {
  const $ = (sel) => document.querySelector(sel);

  function scrollBottom() {
    const el = $("#chat-scroll");
    if (el) el.scrollTop = el.scrollHeight;
  }

  function autosize(t) {
    t.style.height = "auto";
    t.style.height = Math.min(t.scrollHeight, 220) + "px";
  }

  // --- chips (what's attached to the next message) -------------------------
  const state = { edit: null, ref: null, file: null };

  function renderChips() {
    const box = $("#chips");
    if (!box) return;
    box.innerHTML = "";
    const add = (key, label, thumb) => {
      const c = document.createElement("span");
      c.className = "chip" + (key === "edit" ? " chip-edit" : "");
      if (thumb) {
        const img = document.createElement("img");
        img.src = thumb;
        c.appendChild(img);
      }
      c.appendChild(document.createTextNode(label));
      const x = document.createElement("button");
      x.type = "button";
      x.textContent = "×";
      x.title = "Remove";
      x.onclick = () => clear(key);
      c.appendChild(x);
      box.appendChild(c);
    };
    if (state.edit) add("edit", `Editing image #${state.edit.id} — describe the fix`, state.edit.thumb);
    if (state.ref) add("ref", `Reference: image #${state.ref.id}`, state.ref.thumb);
    if (state.file) add("file", `Reference: ${state.file.name}`, state.file.thumb);

    $("#parent_id").value = state.edit ? state.edit.id : "";
    $("#ref_gen_id").value = state.ref ? state.ref.id : "";
    const p = $("#prompt");
    if (p) p.placeholder = state.edit
      ? "Describe the fix, e.g. “change the crate text to say TECHNOLOGY, change nothing else”"
      : "Describe the cartoon… (Enter to send, Shift+Enter for a new line)";
    const styleSel = $("#style-select");
    if (styleSel) styleSel.disabled = !!state.edit; // edits keep the original image's style
  }

  function clear(key) {
    state[key] = null;
    if (key === "file") $("#file-input").value = "";
    renderChips();
  }

  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-action]");
    if (btn) {
      const item = { id: btn.dataset.id, thumb: btn.dataset.thumb };
      if (btn.dataset.action === "edit") state.edit = item;
      if (btn.dataset.action === "ref") state.ref = item;
      renderChips();
      $("#prompt").focus();
      return;
    }
    const fill = e.target.closest("[data-fill]");
    if (fill) {
      const p = $("#prompt");
      p.value = fill.dataset.fill;
      autosize(p);
      p.focus();
    }
  });

  document.addEventListener("change", (e) => {
    if (e.target.id === "file-input") {
      const f = e.target.files[0];
      if (!f) return clear("file");
      state.file = { name: f.name, thumb: URL.createObjectURL(f) };
      renderChips();
    }
    if (e.target.matches("[data-remember]")) {
      try {
        const v = e.target.type === "checkbox" ? String(e.target.checked) : e.target.value;
        localStorage.setItem("cg:" + e.target.id, v);
      } catch (_) {}
    }
  });

  function restoreRemembered() {
    document.querySelectorAll("[data-remember]").forEach((el) => {
      try {
        const v = localStorage.getItem("cg:" + el.id);
        if (v === null) return;
        if (el.type === "checkbox") el.checked = v === "true";
        else if ([...el.options].some((o) => o.value === v)) el.value = v;
      } catch (_) {}
    });
  }

  document.addEventListener("keydown", (e) => {
    if (e.target.id === "prompt" && e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      const form = $("#composer");
      if (form && e.target.value.trim()) form.requestSubmit();
    }
  });

  document.addEventListener("input", (e) => {
    if (e.target.id === "prompt") autosize(e.target);
  });

  // --- HTMX lifecycle --------------------------------------------------------
  document.addEventListener("htmx:beforeRequest", () => {
    const w = $("#welcome");
    if (w) w.remove();
    setTimeout(scrollBottom, 30);
  });

  document.addEventListener("htmx:afterRequest", (e) => {
    if (e.detail.elt && e.detail.elt.id === "composer" && e.detail.successful) {
      const p = $("#prompt");
      p.value = "";
      autosize(p);
      state.edit = null;
      state.ref = null;
      clear("file");
    }
    if (!e.detail.successful) {
      const box = $("#messages");
      if (box) box.insertAdjacentHTML(
        "beforeend",
        '<div class="row row-bot"><div class="avatar">✒️</div><div class="bubble bubble-bot"><div class="error-box"><strong>The server didn’t respond properly.</strong> Check the terminal running <code>runserver</code> for details, then try again.</div></div></div>'
      );
    }
  });

  document.addEventListener("htmx:afterSettle", () => setTimeout(scrollBottom, 50));
  document.addEventListener("load", (e) => { if (e.target.tagName === "IMG") scrollBottom(); }, true);

  document.addEventListener("DOMContentLoaded", () => {
    restoreRemembered();
    renderChips();
    scrollBottom();
    const target = location.hash && document.querySelector(location.hash);
    if (target) target.scrollIntoView({ block: "center" });
  });
})();
