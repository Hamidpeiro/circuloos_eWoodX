/* eWoodX — projection settings UI. Python owns every setting and its validation.
 * All edits are partial requests to the existing /api/projector/display endpoint.
 */
(() => {
  "use strict";
  const defaults = Object.freeze({
    color_mode: "fabrication", line_pattern_mode: "manual", line_width_mode: "manual", text_size_mode: "manual",
    cut_width_px: 3, mill_width_px: 2, point_radius_px: 7, font_scale: 0.45, text_stroke_px: 1,
    minimum_source_width_mm: 0.5, pdf_cap_height_ratio: 0.7,
  });
  const handdrawDefaults = Object.freeze({
    show_handdraw: true, handdraw_color_mode: "class", handdraw_color: "#FFFFFF", handdraw_line_width_px: 2,
  });
  const i18n = {
    en: {
      view_layers: "Layers", hint_layers: "Layer visibility controls the native Design projection · Handdraw and mosaic guidance are independent",
      projection_styling: "Projection Styling", projection_design_styles: "Design geometry", projection_color_mode: "Geometry color",
      projection_fabrication: "Fabrication", projection_source: "Source", projection_layer: "Layer",
      projection_line_pattern: "Line pattern", projection_solid: "Solid", projection_manual: "Manual",
      projection_line_width: "Line width", projection_text_size: "Text size", projection_cut_width: "Cut width (px)",
      projection_mill_width: "Mill width (px)", projection_point_radius: "Point radius (px)", projection_font_scale: "Font scale",
      projection_text_stroke: "Text stroke (px)", projection_min_width: "Minimum CAD lineweight (mm)", projection_pdf_ratio: "PDF cap-height ratio",
      projection_fallback: "Manual values are also used as fallbacks when source properties are unavailable. Source colors may be adjusted for visibility.",
      projection_raster_note: "Raster display is configured separately under Drawing. Layer visibility controls vector geometry, not embedded raster pixels.",
      projection_advanced: "Advanced source conversion", projection_sensed: "Sensed geometry", projection_show_handdraw: "Show handdraw",
      projection_handdraw_mode: "Handdraw colors", projection_class_colors: "Detection class", projection_custom_color: "Custom",
      projection_handdraw_color: "Custom handdraw color", projection_handdraw_width: "Handdraw width (px)",
      projection_handdraw_note: "Projection visibility is independent of sensing detection. These controls affect the native Design projection.",
      projection_reset: "Reset styling", projection_preview_missing: "Effective preview unavailable. Verify the updated Python backend.",
      projection_connected: "Design stream connected · Updates are published when unblanked.",
      projection_local: "Local preview · Connect the Design stream to publish to the projector.",
      projection_blanked: "Preview blanked · Design publication is paused.",
      projection_error: "Projection update failed", projection_saving: "Updating projection…", projection_ready: "Settings synchronized",
      layers_heading: "Drawing layers", layers_empty: "Import a vector drawing to manage its layers.", layers_show_all: "Show all",
      layers_hide_all: "Hide all", layers_restore: "Restore visibility", layers_visible: "Visible", layers_name: "Layer / entities",
      layers_source_color: "Source color", layers_edit_color: "Layer color", layers_role: "Role", layers_isolate: "Isolate",
      layers_isolate_end: "Restore", layers_role_cut: "Cut", layers_role_mill: "Mill", layers_role_points: "Points",
      layers_role_reference: "Reference (existing)", layers_entities: "entities", layers_source_unknown: "No layer-level source color",
      layers_color_note: "Roles and colors are independent. Editable colors affect projection in Layer mode; Source preserves entity colors.",
      layers_raster_note: "Embedded raster pixels remain visible even if their extracted vector layers are hidden.",
      layers_role_note: "Roles do not convert line geometry into drill points. Handdraw and mosaic guidance are independent.",
      layers_failed: "Layer update failed", layers_updating: "Updating layers…", layers_visible_count: "visible",
      layers_design_changed: "The drawing changed. Select the layer again.",
    },
    es: {
      view_layers: "Capas", hint_layers: "La visibilidad controla la proyección de diseño · Los trazos y las guías de mosaico son independientes",
      projection_styling: "Estilo de proyección", projection_design_styles: "Geometría de diseño", projection_color_mode: "Color de geometría",
      projection_fabrication: "Fabricación", projection_source: "Original", projection_layer: "Capa",
      projection_line_pattern: "Tipo de línea", projection_solid: "Continua", projection_manual: "Manual",
      projection_line_width: "Grosor de línea", projection_text_size: "Tamaño de texto", projection_cut_width: "Grosor corte (px)",
      projection_mill_width: "Grosor fresado (px)", projection_point_radius: "Radio punto (px)", projection_font_scale: "Escala tipográfica",
      projection_text_stroke: "Trazo texto (px)", projection_min_width: "Grosor CAD mínimo (mm)", projection_pdf_ratio: "Proporción altura PDF",
      projection_fallback: "Los valores manuales se usan si faltan propiedades originales. Los colores pueden ajustarse para mejorar la visibilidad.",
      projection_raster_note: "El ráster se configura en Dibujo. Las capas controlan vectores, no píxeles de la imagen.",
      projection_advanced: "Conversión avanzada", projection_sensed: "Geometría detectada", projection_show_handdraw: "Mostrar trazos detectados",
      projection_handdraw_mode: "Color de trazos", projection_class_colors: "Clase detectada", projection_custom_color: "Personalizado",
      projection_handdraw_color: "Color personalizado", projection_handdraw_width: "Grosor de trazos (px)",
      projection_handdraw_note: "La visibilidad no cambia la detección. Estos controles afectan la proyección nativa de diseño.",
      projection_reset: "Restablecer estilo", projection_preview_missing: "Vista efectiva no disponible. Comprueba el backend Python actualizado.",
      projection_connected: "Flujo de diseño conectado · Se publican cambios sin bloqueo de proyección.",
      projection_local: "Vista local · Conecta el flujo de diseño para publicar al proyector.",
      projection_blanked: "Vista apagada · Publicación de diseño en pausa.",
      projection_error: "Error al actualizar la proyección", projection_saving: "Actualizando proyección…", projection_ready: "Ajustes sincronizados",
      layers_heading: "Capas del dibujo", layers_empty: "Importa un dibujo vectorial para gestionar sus capas.", layers_show_all: "Mostrar todas",
      layers_hide_all: "Ocultar todas", layers_restore: "Restaurar visibilidad", layers_visible: "Visible", layers_name: "Capa / entidades",
      layers_source_color: "Color original", layers_edit_color: "Color de capa", layers_role: "Función", layers_isolate: "Aislar",
      layers_isolate_end: "Restaurar", layers_role_cut: "Corte", layers_role_mill: "Fresado", layers_role_points: "Puntos",
      layers_role_reference: "Referencia (existente)", layers_entities: "entidades", layers_source_unknown: "Sin color original de capa",
      layers_color_note: "La función y el color son independientes. El color editable se usa en modo Capa; Original conserva el color de cada entidad.",
      layers_raster_note: "Los píxeles ráster permanecen visibles aunque se oculten las capas vectoriales extraídas.",
      layers_role_note: "La función no convierte líneas en puntos de taladrado. Los trazos y guías de mosaico son independientes.",
      layers_failed: "Error al actualizar capas", layers_updating: "Actualizando capas…", layers_visible_count: "visibles",
      layers_design_changed: "El dibujo cambió. Selecciona de nuevo la capa.",
    },
    nl: {
      view_layers: "Lagen", hint_layers: "Laagzichtbaarheid bepaalt de Design-projectie · Handgetekende vormen en mozaïekhulplijnen zijn onafhankelijk",
      projection_styling: "Projectiestijl", projection_design_styles: "Ontwerpgeometrie", projection_color_mode: "Geometriekleur",
      projection_fabrication: "Fabricage", projection_source: "Bron", projection_layer: "Laag",
      projection_line_pattern: "Lijntype", projection_solid: "Doorlopend", projection_manual: "Handmatig",
      projection_line_width: "Lijndikte", projection_text_size: "Tekstgrootte", projection_cut_width: "Snijdikte (px)",
      projection_mill_width: "Freesdikte (px)", projection_point_radius: "Puntstraal (px)", projection_font_scale: "Tekstschaal",
      projection_text_stroke: "Tekstdikte (px)", projection_min_width: "Min. CAD-lijndikte (mm)", projection_pdf_ratio: "PDF-kapitaalhoogteverhouding",
      projection_fallback: "Handmatige waarden zijn ook de terugvaloptie bij ontbrekende bronstijlen. Bronkleuren kunnen worden aangepast voor zichtbaarheid.",
      projection_raster_note: "Rasterweergave wordt apart ingesteld onder Tekening. Lagen regelen vectoren, niet rasterpixels.",
      projection_advanced: "Geavanceerde bronconversie", projection_sensed: "Gedetecteerde geometrie", projection_show_handdraw: "Toon handgetekende vormen",
      projection_handdraw_mode: "Vormkleuren", projection_class_colors: "Detectieklasse", projection_custom_color: "Aangepast",
      projection_handdraw_color: "Aangepaste kleur", projection_handdraw_width: "Vormlijndikte (px)",
      projection_handdraw_note: "Zichtbaarheid staat los van detectie. Deze instellingen gelden voor de native Design-projectie.",
      projection_reset: "Stijl herstellen", projection_preview_missing: "Effectieve preview ontbreekt. Controleer de bijgewerkte Python-backend.",
      projection_connected: "Design-stream verbonden · Wijzigingen worden verstuurd als de projectie niet is geblokkeerd.",
      projection_local: "Lokale preview · Verbind de Design-stream om naar de projector te sturen.",
      projection_blanked: "Preview uitgeschakeld · Publicatie gepauzeerd.",
      projection_error: "Projectie bijwerken mislukt", projection_saving: "Projectie bijwerken…", projection_ready: "Instellingen gesynchroniseerd",
      layers_heading: "Tekenlagen", layers_empty: "Importeer een vectortekening om lagen te beheren.", layers_show_all: "Alles tonen",
      layers_hide_all: "Alles verbergen", layers_restore: "Zichtbaarheid herstellen", layers_visible: "Zichtbaar", layers_name: "Laag / entiteiten",
      layers_source_color: "Bronkleur", layers_edit_color: "Laagkleur", layers_role: "Rol", layers_isolate: "Isoleren",
      layers_isolate_end: "Herstellen", layers_role_cut: "Snijden", layers_role_mill: "Frezen", layers_role_points: "Punten",
      layers_role_reference: "Referentie (bestaand)", layers_entities: "entiteiten", layers_source_unknown: "Geen bronkleur op laagniveau",
      layers_color_note: "Rol en kleur zijn onafhankelijk. Bewerkbare kleuren gelden in Laag-modus; Bron behoudt de entiteitskleuren.",
      layers_raster_note: "Ingesloten rasterpixels blijven zichtbaar als de geëxtraheerde vectorlagen verborgen zijn.",
      layers_role_note: "Een rol zet lijnen niet om in boorpunten. Handgetekende vormen en mozaïekhulplijnen zijn onafhankelijk.",
      layers_failed: "Laag bijwerken mislukt", layers_updating: "Lagen bijwerken…", layers_visible_count: "zichtbaar",
      layers_design_changed: "De tekening is gewijzigd. Selecteer de laag opnieuw.",
    },
  };

  let api = null, busy = false;
  const controls = () => [...document.querySelectorAll("[data-projection-style], [data-projection-display]")];
  const validHex = (value) => typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value);
  const t = (key) => api?.t(key) || i18n.en[key] || key;

  function render(state, force = false) {
    const display = state?.projector_display || {};
    const styles = { ...defaults, ...(display.projection_style || {}) };
    const hand = { ...handdrawDefaults, ...display };
    const available = !!state?.projection_preview && !!display.projection_style;
    for (const el of controls()) {
      const field = el.dataset.projectionStyle || el.dataset.projectionDisplay;
      const value = el.dataset.projectionStyle ? styles[field] : hand[field];
      // Do not discard an uncommitted number/color edit on unrelated WebSocket updates.
      if (!busy && (force || document.activeElement !== el || el.dataset.projectionDirty !== "true")) {
        if (el.type === "checkbox") el.checked = !!value;
        else if (el.type === "color") el.value = validHex(value) ? value : "#ffffff";
        else if (value !== undefined && String(el.value) !== String(value)) el.value = value;
      }
      let dependentDisabled = false;
      if (el.dataset.projectionDisplay === "handdraw_color") dependentDisabled = !hand.show_handdraw || hand.handdraw_color_mode !== "custom";
      if (["handdraw_color_mode", "handdraw_line_width_px"].includes(el.dataset.projectionDisplay)) dependentDisabled = !hand.show_handdraw;
      el.disabled = !available || busy || dependentDisabled;
    }
    document.querySelectorAll("[data-projection-reset]").forEach(el => { el.disabled = !available || busy; });
    document.querySelectorAll("[data-projection-status]").forEach(el => {
      el.textContent = busy ? t("projection_saving") : !available ? t("projection_preview_missing") :
        display.blanked ? t("projection_blanked") : state.stream?.connected ? t("projection_connected") : t("projection_local");
    });
    document.querySelectorAll("[data-projection-raster-note]").forEach(el => {
      el.classList.toggle("hidden", !state?.design?.has_raster);
    });
  }

  async function send(body) {
    if (busy || !api?.getState()?.projection_preview) return;
    busy = true;
    render(api.getState(), true);
    try {
      await api.post("/api/projector/display", body);
    } catch (error) {
      api.toast(`${t("projection_error")}: ${error?.message || error}`);
    } finally {
      busy = false;
      render(api.getState(), true);
    }
  }

  function bind(config) {
    if (api) return;
    api = config;
    for (const el of controls()) {
      el.addEventListener("input", () => { el.dataset.projectionDirty = "true"; });
      el.addEventListener("blur", () => { delete el.dataset.projectionDirty; render(api.getState()); });
      el.addEventListener("change", () => {
        delete el.dataset.projectionDirty;
        const field = el.dataset.projectionStyle || el.dataset.projectionDisplay;
        let value;
        if (el.type === "checkbox") value = el.checked;
        else if (el.type === "number") {
          value = el.valueAsNumber;
          if (!Number.isFinite(value) || !el.checkValidity()) { render(api.getState(), true); return; }
        } else value = el.value;
        send(el.dataset.projectionStyle ? { projection_style: { [field]: value } } : { [field]: value });
      });
    }
    document.querySelectorAll("[data-projection-reset]").forEach(el => el.addEventListener("click", () => {
      send({ projection_style: { ...defaults }, ...handdrawDefaults });
    }));
    render(api.getState(), true);
  }
  window.eWoodXProjectionSettings = Object.freeze({ i18n, bind, render });
})();
