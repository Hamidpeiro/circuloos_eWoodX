/* eWoodX — runtime stroke overrides for imported Design geometry.
 * Selection is independent of geometry editing. Python resolves inheritance;
 * both projection views consume the same effective payload.
 */
(() => {
  "use strict";
  const i18n = {
    en: {
      width_view: "Styling", width_scope: "Apply to", width_global: "Entire design", width_layer: "Layer", width_object: "Object",
      width_enable: "Override inherited width", width_fallback_mode: "Default width mode",
      width_pick: "Pick object in Table", width_inherit: "Restore inherited width", width_priority: "Object → Layer → Global → Existing settings",
      width_note: "Applies to imported vectors, point markers and text strokes, not raster pixels or fabrication guides.",
      width_fallback_note: "Existing source/manual mode applies to objects without an override. Manual role defaults remain in Settings.",
      width_layer_style: "Line width", width_hint: "Select a layer or object · Drag the width slider to update projection",
      width_select_layer: "Select a layer", width_select_object: "Select an object", width_polyline: "Polyline", width_point: "Point", width_text: "Text",
      width_hidden: "Hidden", width_mixed: "Mixed effective widths", width_inherited: "Inherited", width_override: "Override",
      width_from_global: "Global", width_from_layer: "Layer", width_from_object: "Object", width_from_default: "Source / manual defaults",
      width_updating: "Updating…", width_no_target: "Choose a target to adjust its width.", width_no_backend: "Selective styling requires the updated Python backend.",
      width_inherited_detail: "Move the slider to create an override.", width_own_detail: "More specific overrides take precedence.",
    },
    es: {
      width_view: "Estilo", width_scope: "Aplicar a", width_global: "Todo el diseño", width_layer: "Capa", width_object: "Objeto",
      width_enable: "Personalizar grosor heredado", width_fallback_mode: "Modo de grosor predeterminado",
      width_pick: "Seleccionar objeto en Mesa", width_inherit: "Restaurar grosor heredado", width_priority: "Objeto → Capa → Global → Ajustes existentes",
      width_note: "Afecta a vectores, marcadores de puntos y trazos de texto importados, no al ráster ni a las guías de fabricación.",
      width_fallback_note: "El modo original/manual se aplica sin sobrescritura. Los valores por función siguen en Ajustes.",
      width_layer_style: "Grosor", width_hint: "Selecciona una capa u objeto · Arrastra el control de grosor para actualizar la proyección",
      width_select_layer: "Selecciona una capa", width_select_object: "Selecciona un objeto", width_polyline: "Polilínea", width_point: "Punto", width_text: "Texto",
      width_hidden: "Oculto", width_mixed: "Grosores efectivos mixtos", width_inherited: "Heredado", width_override: "Personalizado",
      width_from_global: "Global", width_from_layer: "Capa", width_from_object: "Objeto", width_from_default: "Valores originales / manuales",
      width_updating: "Actualizando…", width_no_target: "Selecciona un destino para ajustar su grosor.", width_no_backend: "El estilo selectivo requiere el backend Python actualizado.",
      width_inherited_detail: "Mueve el control para personalizar el grosor.", width_own_detail: "Los ajustes más específicos tienen prioridad.",
    },
    nl: {
      width_view: "Stijl", width_scope: "Toepassen op", width_global: "Hele ontwerp", width_layer: "Laag", width_object: "Object",
      width_enable: "Overgenomen dikte overschrijven", width_fallback_mode: "Standaard lijndiktemodus",
      width_pick: "Kies object op tafel", width_inherit: "Overgenomen dikte herstellen", width_priority: "Object → Laag → Globaal → Bestaande instellingen",
      width_note: "Geldt voor geïmporteerde vectoren, puntmarkeringen en tekstlijnen, niet voor rasterpixels of fabricagehulplijnen.",
      width_fallback_note: "De bron/handmatige modus geldt zonder overschrijving. Rolwaarden blijven beschikbaar in Instellingen.",
      width_layer_style: "Lijndikte", width_hint: "Selecteer een laag of object · Versleep de schuifregelaar om de projectie bij te werken",
      width_select_layer: "Selecteer een laag", width_select_object: "Selecteer een object", width_polyline: "Polylijn", width_point: "Punt", width_text: "Tekst",
      width_hidden: "Verborgen", width_mixed: "Gemengde effectieve diktes", width_inherited: "Overgenomen", width_override: "Overschreven",
      width_from_global: "Globaal", width_from_layer: "Laag", width_from_object: "Object", width_from_default: "Bron / handmatige waarden",
      width_updating: "Bijwerken…", width_no_target: "Kies een doel om de dikte aan te passen.", width_no_backend: "Selectieve stijl vereist de bijgewerkte Python-backend.",
      width_inherited_detail: "Verplaats de schuifregelaar om de dikte te overschrijven.", width_own_detail: "Specifiekere instellingen hebben voorrang.",
    },
  };

  const $ = (id) => document.getElementById(id);
  const t = (key) => api?.t(key) || i18n.en[key] || key;
  const layers = (state) => state?.design?.layers || [];
  const targets = (state) => state?.projection_style_targets || [];
  const objects = (state) => state?.table_preview?.projection_objects || [];
  const currentId = (state) => state?.design?.design_id ?? null;
  const own = (map, key) => key != null && map && Object.hasOwn(map, key) ? map[key] : null;
  const clampWidth = (value) => Math.min(64, Math.max(1, Math.round(Number(value) || 3)));

  let api = null, designId = null, scope = "global", layerName = "", objectId = "", picking = false;
  let layerSignature = "", objectSignature = "", timer = null, inFlight = null;
  const pending = new Map();
  const UPDATE_INTERVAL_MS = 100;

  function selectionKey(id, selectedScope, target) {
    return JSON.stringify([id, selectedScope, target]);
  }

  function selection(state) {
    if (!state?.projection_width_overrides) return null;
    if (scope === "layer" && !layers(state).some(l => l.name === layerName)) return null;
    if (scope === "object" && !targets(state).some(o => o.id === objectId)) return null;
    const target = scope === "layer" ? layerName : scope === "object" ? objectId : null;
    const id = currentId(state);
    return { design_id: id, scope, target, key: selectionKey(id, scope, target) };
  }

  function populate(select, items, placeholder, signature) {
    const next = JSON.stringify([document.documentElement.lang, items]);
    if (next === signature) return signature;
    const fragment = document.createDocumentFragment();
    const empty = document.createElement("option");
    empty.value = "";
    empty.textContent = t(placeholder);
    fragment.append(empty);
    for (const [value, label] of items) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      fragment.append(option);
    }
    select.replaceChildren(fragment);
    return next;
  }

  function inheritedWidth(state, selected) {
    const overrides = state.projection_width_overrides;
    const target = selected.scope === "object" ? targets(state).find(o => o.id === selected.target) : null;
    const layer = target?.layer ?? (selected.scope === "layer" ? selected.target : null);
    const values = objects(state).filter(o => selected.scope === "global" ||
      (selected.scope === "layer" ? o.layer === layer : o.id === selected.target));
    const widths = [...new Set(values.map(o => o.style?.line_width_mm > 0
      ? `${Number(o.style.line_width_mm.toFixed(3))} mm` : `${o.style?.line_width_px ?? 3} px`))];
    const effective = widths.length > 1 ? t("width_mixed") : widths[0] || "—";
    const base = selected.scope === "object" ? own(overrides.layers, layer) : null;
    const parent = base != null ? { value: base, from: "width_from_layer" } :
      selected.scope !== "global" && overrides.global != null ? { value: overrides.global, from: "width_from_global" } :
      { value: null, from: "width_from_default" };
    const fallback = state.projector_display?.projection_style || {};
    const role = layers(state).find(l => l.name === layer)?.role;
    const defaultWidth = target?.type === "point" ? 2 : target?.type === "text" ? fallback.text_stroke_px ?? 1 :
      role === "mill" ? fallback.mill_width_px ?? 2 : fallback.cut_width_px ?? 3;
    const value = parent.value ?? (widths.length === 1 && widths[0].endsWith(" px")
      ? parseInt(widths[0], 10) : defaultWidth);
    return { value: clampWidth(value), from: parent.from, effective };
  }

  function savedWidth(state, selected) {
    const overrides = state.projection_width_overrides;
    if (selected.scope === "global") return overrides.global;
    return own(selected.scope === "layer" ? overrides.layers : overrides.objects, selected.target);
  }

  function render(state) {
    if (!api) return;
    const available = !!state?.projection_width_overrides;
    const id = currentId(state);
    if (id !== designId) {
      designId = id;
      layerName = objectId = "";
      picking = false;
      // Never send a queued edit from an earlier drawing to a new one.
      for (const [key, request] of pending) if (request.design_id !== id) pending.delete(key);
    }
    const layerItems = layers(state);
    const objectItems = targets(state);
    const visible = new Set(layerItems.filter(l => l.visible).map(l => l.name));
    if (!layerItems.some(l => l.name === layerName)) layerName = "";
    if (!objectItems.some(o => o.id === objectId)) objectId = "";
    layerSignature = populate($("widthLayerTarget"), layerItems.map(l => [l.name,
      `${l.name}${l.visible ? "" : ` · ${t("width_hidden")}`}`]), "width_select_layer", layerSignature);
    objectSignature = populate($("widthObjectTarget"), objectItems.map(o => [o.id,
      `${o.id} · ${o.layer} · ${t(`width_${o.type}`)}${o.text || o.name ? ` · ${o.text || o.name}` : ""}${visible.has(o.layer) ? "" : ` · ${t("width_hidden")}`}`]),
      "width_select_object", objectSignature);
    $("widthScope").value = scope;
    $("widthScope").disabled = !available;
    $("widthLayerField").classList.toggle("hidden", scope !== "layer");
    $("widthObjectField").classList.toggle("hidden", scope !== "object");
    $("widthLayerTarget").value = layerName;
    $("widthObjectTarget").value = objectId;
    $("widthLayerTarget").disabled = !available || !layerItems.length;
    $("widthObjectTarget").disabled = !available || !objectItems.length;
    $("widthPickObject").disabled = !available || !objectItems.length;
    if (!available || !objectItems.length) picking = false;
    $("widthPickObject").checked = picking;

    const selected = selection(state);
    const slider = $("widthSlider"), reset = $("widthInherit"), enable = $("widthOverrideEnabled");
    slider.disabled = !selected;
    enable.disabled = !selected;
    enable.checked = false;
    reset.disabled = true;
    if (!selected) {
      $("widthValue").textContent = "—";
      $("widthInheritance").textContent = t(available ? "width_no_target" : "width_no_backend");
      return;
    }

    const queued = pending.get(selected.key) || (inFlight?.key === selected.key ? inFlight : null);
    const explicit = queued ? queued.width_px : savedWidth(state, selected);
    const inherited = inheritedWidth(state, selected);
    const value = explicit ?? inherited.value;
    slider.value = String(clampWidth(value));
    $("widthValue").textContent = `${slider.value} px`;
    const origin = explicit != null ? t("width_override") : `${t("width_inherited")} · ${t(inherited.from)}`;
    $("widthInheritance").textContent = `${origin} · ${queued ? t("width_updating") : inherited.effective}. ${t(explicit == null ? "width_inherited_detail" : "width_own_detail")}`;
    reset.disabled = explicit == null;
    enable.checked = explicit != null;
  }

  // Latest-value coalescing per target. At most one request in flight,
  // and a final change event immediately flushes the last slider value.
  function queueWidth(value, final = false) {
    const state = api.getState(), selected = selection(state);
    if (!selected) return;
    const existing = pending.get(selected.key) || (inFlight?.key === selected.key ? inFlight : null);
    const prior = existing ? existing.width_px : savedWidth(state, selected);
    if (prior !== value) pending.set(selected.key, { ...selected, width_px: value });
    // Avoid rebuilding target menus or traversing the entire drawing for
    // every pointer movement. The response will refresh inherited values.
    if (value != null) {
      $("widthSlider").value = String(value);
      $("widthValue").textContent = `${value} px`;
      $("widthOverrideEnabled").checked = true;
      $("widthInherit").disabled = false;
      $("widthInheritance").textContent = `${t("width_override")} · ${t("width_updating")}`;
    } else {
      render(state);
    }
    if (final) {
      clearTimeout(timer);
      timer = null;
      void flush();
    } else if (timer == null && pending.size) {
      timer = setTimeout(() => { timer = null; void flush(); }, UPDATE_INTERVAL_MS);
    }
  }

  async function flush() {
    if (inFlight || !pending.size) return;
    const request = pending.values().next().value;
    pending.delete(request.key);
    if (request.design_id !== currentId(api.getState())) { void flush(); return; }
    inFlight = request;
    try {
      const { key, ...body } = request;
      await api.post("/api/design/style/width", body, request.design_id);
    } catch (error) {
      api.toast(`${t("projection_error")}: ${error?.message || error}`);
    } finally {
      inFlight = null;
      render(api.getState());
      if (pending.size && timer == null) {
        timer = setTimeout(() => { timer = null; void flush(); }, UPDATE_INTERVAL_MS);
      }
    }
  }

  function refreshSelection() {
    render(api.getState());
    api.refreshSelection();
  }

  function selectLayer(name) {
    if (!layers(api.getState()).some(l => l.name === name)) return;
    scope = "layer";
    layerName = name;
    picking = false;
    api.openStyling();
    refreshSelection();
  }

  function selectObject(id) {
    scope = "object";
    objectId = id || "";
    refreshSelection();
  }

  function isPicking() {
    return scope === "object" && picking && !!api?.getState()?.design;
  }

  function distanceToSegment(x, y, a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1];
    const lengthSq = dx * dx + dy * dy;
    const f = lengthSq < 1e-12 ? 0 : Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / lengthSq));
    return Math.hypot(x - a[0] - f * dx, y - a[1] - f * dy);
  }

  // Match the browser label renderer's approximate font metrics and
  // Y-up glyph transform. The same geometry is used for picking/highlights.
  function textBounds(ctx, object, scale) {
    const s = object.style || {}, physical = Number(s.text_height_mm) || 0;
    const capHeight = physical > 0 ? physical : 21 * (s.font_scale ?? 0.6) / scale;
    ctx.save();
    ctx.font = '100px "JetBrains Mono", Consolas, monospace';
    const cap = ctx.measureText("H").actualBoundingBoxAscent || 72;
    ctx.font = `${Math.max(0.01, capHeight * 100 / cap)}px "JetBrains Mono", Consolas, monospace`;
    ctx.textAlign = ["center", "right"].includes(s.alignment) ? s.alignment : "left";
    const m = ctx.measureText(String(object.text || "").slice(0, 256));
    const left = Number.isFinite(m.actualBoundingBoxLeft) ? -m.actualBoundingBoxLeft :
      ctx.textAlign === "center" ? -m.width / 2 : ctx.textAlign === "right" ? -m.width : 0;
    const right = Number.isFinite(m.actualBoundingBoxRight) ? m.actualBoundingBoxRight : left + m.width;
    const ascent = m.actualBoundingBoxAscent || capHeight, descent = m.actualBoundingBoxDescent || capHeight * 0.2;
    ctx.restore();
    const angle = physical > 0 ? (s.rotation_deg || 0) * Math.PI / 180 : 0;
    const sign = physical > 0 && s.coordinate_system === "y_up" && s.mirrored ? 1 : -1;
    return [[left, -ascent], [right, -ascent], [right, descent], [left, descent]].map(([x, y]) => [
      object.position_mm[0] + x * Math.cos(angle) - y * sign * Math.sin(angle),
      object.position_mm[1] + x * Math.sin(angle) + y * sign * Math.cos(angle),
    ]);
  }

  function boundsPoints(ctx, object, scale) {
    if (object.type === "polyline") return object.points_mm || [];
    if (!object.position_mm) return [];
    if (object.type === "text") return textBounds(ctx, object, scale);
    const r = (object.style?.radius_px ?? 7) / scale, [x, y] = object.position_mm;
    return [[x-r,y-r],[x+r,y+r]];
  }

  function pointInPolygon(x, y, polygon) {
    let inside = false;
    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      const a = polygon[i], b = polygon[j];
      if ((a[1] > y) !== (b[1] > y) && x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]) inside = !inside;
    }
    return inside;
  }

  function pickAt(x, y, scale, ctx) {
    if (!isPicking() || !Number.isFinite(scale) || scale <= 0) return;
    const tolerance = 9 / scale;
    let best = null, bestDistance = Infinity, bestZ = -Infinity;
    for (const object of objects(api.getState())) {
      if (!object.id || object.visible === false) continue;
      const style = object.style || {};
      const halfWidth = style.line_width_mm > 0 ? style.line_width_mm / 2 : (style.line_width_px ?? 2) / (2 * scale);
      let distance = Infinity;
      if (object.type === "polyline") {
        const p = object.points_mm || [];
        for (let i = 1; i < p.length; i++) distance = Math.min(distance, distanceToSegment(x, y, p[i-1], p[i]));
        if (object.closed && p.length > 2) distance = Math.min(distance, distanceToSegment(x, y, p.at(-1), p[0]));
      } else if (object.type === "point" && object.position_mm) {
        distance = Math.max(0, Math.hypot(x-object.position_mm[0], y-object.position_mm[1]) - (style.radius_px ?? 7) / scale);
      } else if (object.type === "text" && object.position_mm) {
        const p = textBounds(ctx, object, scale);
        distance = pointInPolygon(x, y, p) ? 0 : Math.min(...p.map((a, i) => distanceToSegment(x, y, a, p[(i+1)%p.length])));
      }
      if (distance > tolerance + halfWidth) continue;
      const z = object.z_index || 0;
      if (distance < bestDistance || (distance === bestDistance && z >= bestZ)) {
        best = object.id;
        bestDistance = distance;
        bestZ = z;
      }
    }
    selectObject(best);
  }

  function drawSelection(ctx, items, scale) {
    if (!api || scope === "global") return;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity, pad = 5 / scale;
    for (const object of items) {
      if (object.visible === false || (scope === "layer" ? object.layer !== layerName : object.id !== objectId)) continue;
      const style = object.style || {};
      pad = Math.max(pad, 5 / scale + (style.line_width_mm > 0 ? style.line_width_mm / 2 : (style.line_width_px ?? 2) / (2 * scale)));
      for (const [x, y] of boundsPoints(ctx, object, scale)) {
        minX = Math.min(minX, x); minY = Math.min(minY, y);
        maxX = Math.max(maxX, x); maxY = Math.max(maxY, y);
      }
    }
    if (!Number.isFinite(minX)) return;
    ctx.save();
    ctx.setLineDash([6 / scale, 4 / scale]);
    ctx.lineWidth = 1.5 / scale;
    ctx.strokeStyle = "#0C93B5";
    ctx.strokeRect(minX-pad, minY-pad, maxX-minX+2*pad, maxY-minY+2*pad);
    ctx.restore();
  }

  function bind(config) {
    if (api) return;
    api = config;
    $("widthScope").addEventListener("change", ev => {
      scope = ev.target.value;
      picking = scope === "object";
      refreshSelection();
    });
    $("widthLayerTarget").addEventListener("change", ev => { layerName = ev.target.value; refreshSelection(); });
    $("widthObjectTarget").addEventListener("change", ev => selectObject(ev.target.value));
    $("widthPickObject").addEventListener("change", ev => { picking = !!ev.target.checked; refreshSelection(); });
    $("widthSlider").addEventListener("input", ev => queueWidth(clampWidth(ev.target.value)));
    $("widthSlider").addEventListener("change", ev => queueWidth(clampWidth(ev.target.value), true));
    $("widthOverrideEnabled").addEventListener("change", ev => {
      queueWidth(ev.target.checked ? clampWidth($("widthSlider").value) : null, true);
    });
    $("widthInherit").addEventListener("click", () => queueWidth(null, true));
    render(api.getState());
  }

  window.eWoodXProjectionWidths = Object.freeze({ i18n, bind, render, selectLayer, isPicking, pickAt, drawSelection });
})();
