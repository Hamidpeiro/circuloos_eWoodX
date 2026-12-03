/* eWoodX — shared Layers tab and drawer panel.
 * Both surfaces reflect the same Design Composer state. No local geometry hiding.
 * Bulk visibility uses one backend request; temporary isolation is reversible.
 */
(() => {
  "use strict";
  let api = null, busy = false, isolation = null, signature = "", designId = null;
  const $ = (id) => document.getElementById(id);
  const t = (k) => api?.t(k) || k;
  const layers = (state) => Array.isArray(state?.design?.layers) ? state.design.layers : [];
  const currentId = (state) => state?.design?.design_id ?? null;
  const visibility = (items) => Object.fromEntries(items.map(l => [l.name, !!l.visible]));
  const sameVisibility = (a, b) => !!a && !!b && Object.keys(a).length === Object.keys(b).length &&
    Object.keys(a).every(k => Object.hasOwn(b, k) && a[k] === b[k]);
  const validColor = v => typeof v === "string" && /^#[0-9a-f]{6}$/i.test(v);
  const widthOverride = (state, name) => {
    const values = state?.projection_width_overrides?.layers;
    return values && Object.hasOwn(values, name) ? values[name] : null;
  };

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function button(key, action) {
    const b = el("button", "btn-ghost btn-sm", t(key));
    b.type = "button";
    b.disabled = busy;
    b.addEventListener("click", action);
    return b;
  }
  function selectOption(value, key, current) {
    const opt = el("option", "", t(key));
    opt.value = value;
    opt.selected = value === current;
    return opt;
  }

  async function perform(url, body, after) {
    if (busy || !api?.getState()?.design) return;
    const expectedId = currentId(api.getState());
    busy = true;
    render(api.getState(), true);
    try {
      await api.post(url, body, expectedId);
      if (currentId(api.getState()) === expectedId && after) after();
    } catch (error) {
      api.toast(`${t("layers_failed")}: ${error?.message || error}`);
    } finally {
      busy = false;
      render(api.getState(), true);
    }
  }
  function bulk(next, after) {
    return perform("/api/design/layers/visibility", { visibility: next }, after);
  }
  function showAll(value) {
    return bulk(Object.fromEntries(layers(api.getState()).map(l => [l.name, value])), () => { isolation = null; });
  }
  function restore() {
    if (!isolation) return;
    const original = isolation.original;
    return bulk(original, () => { isolation = null; });
  }
  function isolate(name) {
    const state = api.getState(), items = layers(state);
    if (isolation?.name === name) return restore();
    const before = isolation?.original || visibility(items);
    const next = Object.fromEntries(items.map(l => [l.name, l.name === name]));
    return bulk(next, () => {
      isolation = { id: currentId(api.getState()), name, original: before, expected: next };
    });
  }
  function single(name, patch) {
    return perform("/api/design/layer", { name, ...patch }, () => {
      if (Object.hasOwn(patch, "visible")) isolation = null;
    });
  }

  function makeRow(layer) {
    const row = el("div", `ew-layer-row${layer.visible ? "" : " ew-layer-off"}`);
    row.dataset.layerName = layer.name;
    const checkbox = el("input", "ew-layer-visible");
    checkbox.type = "checkbox";
    checkbox.checked = !!layer.visible;
    checkbox.disabled = busy;
    checkbox.setAttribute("aria-label", `${t("layers_visible")}: ${layer.name}`);
    checkbox.addEventListener("change", () => single(layer.name, { visible: checkbox.checked }));
    const name = el("div", "ew-layer-label");
    const title = el("span", "ew-layer-name", layer.name);
    title.title = layer.name;
    name.append(title, el("span", "ew-layer-count", `${layer.entity_count ?? 0} ${t("layers_entities")}`));
    if (api?.selectStyleLayer && api.getState()?.projection_width_overrides) {
      const width = widthOverride(api.getState(), layer.name);
      const style = button("width_layer_style", () => api.selectStyleLayer(layer.name));
      style.classList.add("ew-layer-width-link");
      style.textContent += width == null ? "" : ` · ${width} px`;
      style.setAttribute("aria-label", `${t("width_layer_style")}: ${layer.name}`);
      name.append(style);
    }
    const source = el("span", "ew-layer-source");
    const sourceColor = layer.source_style?.color;
    if (validColor(sourceColor)) {
      source.style.backgroundColor = sourceColor;
      source.title = `${t("layers_source_color")}: ${sourceColor}`;
    } else {
      source.classList.add("ew-layer-source-unknown");
      source.textContent = "—";
      source.title = t("layers_source_unknown");
    }
    source.setAttribute("aria-label", source.title);
    const color = el("input", "ew-layer-color");
    color.type = "color";
    color.value = validColor(layer.color) ? layer.color : "#ffffff";
    color.title = `${t("layers_edit_color")}: ${layer.name} (${color.value})`;
    color.setAttribute("aria-label", `${t("layers_edit_color")}: ${layer.name}`);
    color.disabled = busy;
    color.addEventListener("change", () => single(layer.name, { color: color.value.toUpperCase() }));
    const role = el("select", "ew-layer-role");
    role.setAttribute("aria-label", `${t("layers_role")}: ${layer.name}`);
    role.disabled = busy;
    const current = layer.role || "cut";
    for (const r of ["cut", "mill", "points"]) role.append(selectOption(r, `layers_role_${r}`, current));
    if (!["cut", "mill", "points"].includes(current)) {
      const option = selectOption(current, "layers_role_reference", current);
      option.disabled = true;
      role.append(option);
      role.value = current;
    }
    role.addEventListener("change", () => single(layer.name, { role: role.value }));
    const iso = button(isolation?.name === layer.name ? "layers_isolate_end" : "layers_isolate", () => isolate(layer.name));
    iso.classList.add("ew-layer-isolate");
    iso.setAttribute("aria-label", `${iso.textContent}: ${layer.name}`);
    if (isolation?.name === layer.name) iso.classList.add("is-active");
    row.append(checkbox, name, source, color, role, iso);
    return row;
  }

  function mountPanel(root, state, items) {
    root.replaceChildren();
    const total = items.length, shown = items.filter(l => l.visible).length;
    const heading = el("div", "ew-layer-heading");
    heading.append(el("strong", "label-caps", t("layers_heading")), el("span", "ew-layer-summary", `${shown}/${total} ${t("layers_visible_count")}`));
    root.append(heading);
    if (!total) {
      root.append(el("div", "ew-layer-empty", t("layers_empty")));
      return;
    }
    const toolbar = el("div", "ew-layer-toolbar");
    const all = button("layers_show_all", () => showAll(true));
    const none = button("layers_hide_all", () => showAll(false));
    all.disabled = busy || (shown === total && !isolation);
    none.disabled = busy || (shown === 0 && !isolation);
    toolbar.append(all, none);
    if (isolation) toolbar.append(button("layers_restore", restore));
    root.append(toolbar);
    const header = el("div", "ew-layer-grid-header");
    ["layers_visible", "layers_name", "layers_source_color", "layers_edit_color", "layers_role", "layers_isolate"].forEach(k => {
      const compact = root.id === "layerList" && k === "layers_visible";
      const cell = el("span", compact ? "ew-layer-visible-heading" : "", compact ? "✓" : t(k));
      cell.title = t(k);
      if (compact) cell.setAttribute("aria-label", t(k));
      header.append(cell);
    });
    root.append(header);
    const rows = el("div", "ew-layer-rows");
    items.forEach(item => rows.append(makeRow(item)));
    root.append(rows);
    const note = el("p", "ew-layer-note", t("layers_color_note"));
    root.append(note, el("p", "ew-layer-note", t("layers_role_note")));
    if (state.design?.has_raster) root.append(el("p", "ew-layer-note ew-layer-warning", t("layers_raster_note")));
    if (busy) {
      const status = el("div", "ew-layer-note", t("layers_updating"));
      status.setAttribute("role", "status");
      root.append(status);
    }
  }

  function render(state, force = false) {
    const items = layers(state);
    const nextId = currentId(state);
    if (nextId !== designId) { designId = nextId; isolation = null; }
    // An external visibility change invalidates the reversible isolation state.
    if (!busy && isolation && (isolation.id !== nextId || !sameVisibility(isolation.expected, visibility(items)))) isolation = null;
    const count = $("layersTabCount");
    if (count) count.textContent = `${items.filter(l => l.visible).length}/${items.length}`;
    const drawer = $("layersSection");
    if (drawer) drawer.classList.toggle("hidden", !items.length);
    const nextSignature = JSON.stringify([nextId, document.documentElement.lang, busy, isolation?.name,
      !!state?.design?.has_raster, !!state?.projection_width_overrides,
      items.map(l => [l.name, l.visible, l.role, l.color, l.entity_count, l.source_style?.color,
        widthOverride(state, l.name)])]);
    if (!force && nextSignature === signature) return;
    signature = nextSignature;
    [$("layerList"), $("layersMainPanel")].filter(Boolean).forEach(root => mountPanel(root, state, items));
  }
  function bind(config) {
    if (api) return;
    api = config;
    render(api.getState(), true);
  }
  window.eWoodXLayerPanel = Object.freeze({ bind, render });
})();
