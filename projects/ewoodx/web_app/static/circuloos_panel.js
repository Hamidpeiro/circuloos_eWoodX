/* eWoodX — independent CIRCULOOS / RAMP operator panel.
 * Python owns queries, mapping, identifiers and publication.
 * Browser state is limited to selection display, form drafts and locks.
 */
(() => {
  "use strict";

  const $ = id => document.getElementById(id);
  const BASE = "/api/circuloos";
  const LOCK_KEY = "ewoodx_circuloos_ad_locks_v1";
  const I18N = { en: {}, es: {}, nl: {} };
  // Shared labels integrate with the existing EN / ES / NL switcher.
  const messages = {
    cr_subtitle: ["Finalized local materials · Explicit publication", "Materiales locales finalizados · Publicación explícita", "Voltooide lokale materialen · Expliciete publicatie"],
    cr_scope: ["Workspace & entry", "Espacio de trabajo y sesión", "Werkruimte en sessie"],
    cr_workspace_mode: ["Workspace mode", "Modo de espacio de trabajo", "Werkruimte-modus"],
    cr_workspace: ["Workspace", "Espacio de trabajo", "Werkruimte"],
    cr_last: ["Last used", "Último utilizado", "Laatst gebruikt"],
    cr_existing: ["Existing", "Existente", "Bestaand"],
    cr_entry_mode: ["Entry mode", "Modo de sesión", "Sessiemodus"],
    cr_latest: ["Latest", "Más reciente", "Meest recent"],
    cr_entry: ["Sensing entry", "Sesión de captura", "Scansessie"],
    cr_refresh_scope: ["Refresh workspaces & entries", "Actualizar espacios y sesiones", "Werkruimtes en sessies vernieuwen"],
    cr_options: ["Session options", "Opciones de sesión", "Sessieopties"],
    cr_thickness: ["Include thickness in Wood", "Incluir grosor en Wood", "Dikte opnemen in Wood"],
    cr_context: ["Include NGSI-LD context", "Incluir contexto NGSI-LD", "NGSI-LD-context opnemen"],
    cr_live_enable: ["Allow live publication when opening scope", "Permitir publicación real al abrir la sesión", "Livepublicatie toestaan bij openen van de sessie"],
    cr_tenant: ["Data platform tenant", "Tenant de la plataforma", "Dataplatform-tenant"],
    cr_live_hint: ["Session options apply on Open / apply scope. Offline by default; live publication requires confirmation in the local operator browser.", "Las opciones se aplican al abrir / aplicar selección. Modo sin conexión por defecto; la publicación real requiere confirmación en el navegador local.", "Sessieopties worden toegepast bij openen / selectie toepassen. Standaard offline; livepublicatie vereist bevestiging in de lokale browser."],
    cr_open: ["Open / apply scope", "Abrir / aplicar selección", "Openen / selectie toepassen"],
    cr_close: ["Close session", "Cerrar sesión", "Sessie sluiten"],
    cr_selection: ["Saved entity selection", "Selección de entidades guardadas", "Opgeslagen entiteiten selecteren"],
    cr_entity_mode: ["Entity mode", "Modo de entidad", "Entiteitsmodus"],
    cr_follow: ["Follow latest saved", "Seguir última guardada", "Volg laatst opgeslagen"],
    cr_capture: ["Capture entity", "Entidad de captura", "Scanentiteit"],
    cr_material: ["Individual timber", "Pieza de madera", "Individueel houtdeel"],
    cr_refresh_selection: ["Refresh saved entities", "Actualizar entidades guardadas", "Opgeslagen entiteiten vernieuwen"],
    cr_skipped: ["Incomplete / excluded captures", "Capturas incompletas / excluidas", "Onvolledige / uitgesloten scans"],
    cr_wood: ["Wood material", "Material Wood", "Wood-materiaal"],
    cr_prepare: ["Prepare Wood", "Preparar Wood", "Wood voorbereiden"],
    cr_regenerate: ["Regenerate Wood", "Regenerar Wood", "Wood opnieuw genereren"],
    cr_preview: ["Preview JSON", "Ver JSON", "JSON bekijken"],
    cr_publish_wood: ["Publish Wood", "Publicar Wood", "Wood publiceren"],
    cr_registry: ["Registry & local paths", "Registro y rutas locales", "Register en lokale paden"],
    cr_ads: ["RAMP advertisements", "Anuncios RAMP", "RAMP-advertenties"],
    cr_saved_ad: ["Saved advertisement", "Anuncio guardado", "Opgeslagen advertentie"],
    cr_edit_ad: ["Edit saved ad", "Editar anuncio guardado", "Opgeslagen advertentie bewerken"],
    cr_publish_ad: ["Publish advertisement", "Publicar anuncio", "Advertentie publiceren"],
    cr_ad_note: ["Publish the referenced Wood first. Registry status is the last verified publication, not a live synchronization check.", "Publica primero el Wood referenciado. El registro indica la última publicación verificada, no una sincronización en tiempo real.", "Publiceer eerst het gekoppelde Wood. De registerstatus is de laatst geverifieerde publicatie, geen live synchronisatiecontrole."],
    cr_publish_options: ["Publication options", "Opciones de publicación", "Publicatieopties"],
    cr_overwrite: ["Allow overwrite for the next publication only", "Permitir sobrescritura solo en la próxima publicación", "Overschrijven alleen voor de volgende publicatie toestaan"],
    cr_publish_note: ["Publication uses the saved JSON, never unsaved form values. Every publication needs confirmation.", "La publicación usa el JSON guardado, nunca los valores sin guardar. Cada publicación requiere confirmación.", "Publicatie gebruikt de opgeslagen JSON, nooit niet-opgeslagen formulierwaarden. Elke publicatie vereist bevestiging."],
    cr_ad_editor: ["Advertisement details", "Detalles del anuncio", "Advertentiegegevens"],
    cr_lock_hint: ["Lock individual fields or groups to reuse their values for subsequent new advertisements. Unlock to change them.", "Bloquea campos o grupos para reutilizar sus valores en nuevos anuncios. Desbloquéalos para cambiarlos.", "Vergrendel velden of groepen om waarden opnieuw te gebruiken bij nieuwe advertenties. Ontgrendel ze om te wijzigen."],
    cr_edit_lock_hint: ["Editing a saved advertisement uses its original values. New-ad locks are preserved separately and cannot overwrite them.", "La edición usa los valores del anuncio guardado. Los bloqueos de nuevos anuncios se conservan por separado y no los sobrescriben.", "Bij bewerken worden de opgeslagen waarden gebruikt. Vergrendelingen voor nieuwe advertenties blijven apart bewaard en overschrijven deze niet."],
    cr_new_ad: ["New / reset draft", "Nuevo / reiniciar borrador", "Nieuw / concept wissen"],
    cr_create_ad: ["Create local advertisement", "Crear anuncio local", "Lokale advertentie maken"],
    cr_update_ad: ["Update local advertisement", "Actualizar anuncio local", "Lokale advertentie bijwerken"],
    cr_quantity_note: ["Quantity and refMaterial come from the selected saved Wood payload; they are not editable here.", "La cantidad y refMaterial provienen del Wood guardado; no son editables aquí.", "Hoeveelheid en refMaterial komen uit de opgeslagen Wood-payload en zijn hier niet bewerkbaar."],
    cr_payload: ["Payload preview / result", "Vista previa / resultado", "Payloadvoorbeeld / resultaat"],
    cr_copy: ["Copy JSON", "Copiar JSON", "JSON kopiëren"],
    cr_basic: ["Title & description", "Título y descripción", "Titel en beschrijving"],
    cr_classification: ["Material classification", "Clasificación del material", "Materiaalclassificatie"],
    cr_commercial: ["Availability, price & image", "Disponibilidad, precio e imagen", "Beschikbaarheid, prijs en afbeelding"],
    cr_advanced: ["RAMP defaults & relationships", "Valores RAMP y relaciones", "RAMP-standaarden en relaties"],
    cr_title: ["Title", "Título", "Titel"],
    cr_description: ["Description", "Descripción", "Beschrijving"],
    cr_l0: ["Material type L0", "Tipo de material L0", "Materiaaltype L0"],
    cr_l1: ["Material type L1", "Tipo de material L1", "Materiaaltype L1"],
    cr_category: ["Material category (materialToSellOrBuy)", "Categoría (materialToSellOrBuy)", "Materiaalcategorie (materialToSellOrBuy)"],
    cr_available: ["Available from", "Disponible desde", "Beschikbaar vanaf"],
    cr_price: ["Price", "Precio", "Prijs"],
    cr_image: ["Image URL (optional)", "URL de imagen (opcional)", "Afbeeldings-URL (optioneel)"],
    cr_owner: ["Owner URN", "URN del propietario", "Eigenaar-URN"],
    cr_facility: ["Production facility URN", "URN de instalación", "Productiefaciliteit-URN"],
    cr_country: ["Country code", "Código de país", "Landcode"],
    cr_ad_type: ["Advertisement type", "Tipo de anuncio", "Advertentietype"],
    cr_ad_status: ["Advertisement status", "Estado del anuncio", "Advertentiestatus"],
    cr_form: ["Physical form", "Forma física", "Fysieke vorm"],
    cr_sell: ["Sell", "Venta", "Verkoop"],
    cr_buy: ["Buy", "Compra", "Inkoop"],
    cr_lock: ["Lock", "Bloquear", "Vergrendelen"],
    cr_unlock: ["Unlock", "Desbloquear", "Ontgrendelen"],
    cr_lock_all: ["Lock section", "Bloquear sección", "Sectie vergrendelen"],
    cr_unlock_all: ["Unlock section", "Desbloquear sección", "Sectie ontgrendelen"],
    cr_lock_note: ["Locked values are saved in this browser.", "Los valores bloqueados se guardan en este navegador.", "Vergrendelde waarden worden in deze browser opgeslagen."],
    cr_lock_edit: ["Editing saved values", "Editando valores guardados", "Opgeslagen waarden bewerken"],
    cr_lock_count: ["locked", "bloqueados", "vergrendeld"],
    cr_required: ["required", "obligatorios", "verplicht"],
    cr_offline: ["Offline", "Sin conexión", "Offline"],
    cr_live: ["Live enabled", "Publicación real habilitada", "Live ingeschakeld"],
    cr_no_session: ["No active CIRCULOOS session. Select an existing scope.", "No hay sesión CIRCULOOS activa. Selecciona un espacio existente.", "Geen actieve CIRCULOOS-sessie. Selecteer een bestaande werkruimte."],
    cr_no_options: ["No existing selection", "Sin selección existente", "Geen bestaande selectie"],
    cr_no_capture: ["No finalized captures in this entry yet.", "Aún no hay capturas finalizadas en esta sesión.", "Nog geen voltooide scans in deze sessie."],
    cr_choose_material: ["Select an individual timber", "Selecciona una pieza de madera", "Selecteer een individueel houtdeel"],
    cr_no_material: ["No selected material", "Sin material seleccionado", "Geen geselecteerd materiaal"],
    cr_no_ads: ["No saved advertisements", "No hay anuncios guardados", "Geen opgeslagen advertenties"],
    cr_not_prepared: ["Not prepared", "Sin preparar", "Niet voorbereid"],
    cr_local_only: ["Local only", "Solo local", "Alleen lokaal"],
    cr_published: ["Published", "Publicado", "Gepubliceerd"],
    cr_missing_payload: ["Payload missing", "Falta el payload", "Payload ontbreekt"],
    cr_following: ["Following the latest finalized capture in this entry. Publication is always manual.", "Siguiendo la última captura finalizada de esta sesión. Publicación siempre manual.", "Volgt de laatst voltooide scan in deze sessie. Publicatie is altijd handmatig."],
    cr_fixed: ["Fixed capture selection. New saves do not change it.", "Captura fija. Los nuevos guardados no la cambian.", "Vaste scanselectie. Nieuwe scans wijzigen deze niet."],
    cr_follow_paused: ["Latest selection paused while this draft is being edited.", "Selección más reciente en pausa durante la edición del borrador.", "Volgen van de nieuwste scan gepauzeerd tijdens het bewerken."],
    cr_draft_for: ["Draft pinned to", "Borrador vinculado a", "Concept vastgezet op"],
    cr_new: ["New", "Nuevo", "Nieuw"],
    cr_editing: ["Editing", "Editando", "Bewerken"],
    cr_capture_count: ["timbers", "piezas", "houtdelen"],
    cr_saved_at: ["Saved", "Guardado", "Opgeslagen"],
    cr_availability: ["Availability", "Disponibilidad", "Beschikbaarheid"],
    cr_length: ["Length", "Longitud", "Lengte"],
    cr_width: ["Width", "Ancho", "Breedte"],
    cr_thickness_mm: ["Thickness", "Grosor", "Dikte"],
    cr_area: ["Quantity", "Cantidad", "Hoeveelheid"],
    cr_color: ["Color", "Color", "Kleur"],
    cr_session_opened: ["CIRCULOOS session opened.", "Sesión CIRCULOOS abierta.", "CIRCULOOS-sessie geopend."],
    cr_session_closed: ["CIRCULOOS session closed.", "Sesión CIRCULOOS cerrada.", "CIRCULOOS-sessie gesloten."],
    cr_loading: ["Working…", "Procesando…", "Bezig…"],
    cr_discard: ["Discard unsaved advertisement edits? Locked new-ad values will be retained.", "¿Descartar cambios sin guardar? Se conservan los valores bloqueados para nuevos anuncios.", "Niet-opgeslagen wijzigingen wissen? Vergrendelde waarden voor nieuwe advertenties blijven behouden."],
    cr_live_confirm: ["Enable real CIRCULOOS publication for this session? No network publication occurs until you explicitly publish a saved payload.", "¿Habilitar publicación real para esta sesión? No se publica hasta confirmar explícitamente un payload guardado.", "Echte CIRCULOOS-publicatie voor deze sessie inschakelen? Er wordt pas gepubliceerd na expliciete bevestiging van een opgeslagen payload."],
    cr_publish_confirm: ["Publish this saved NGSI-LD entity to CIRCULOOS?", "¿Publicar esta entidad NGSI-LD guardada en CIRCULOOS?", "Deze opgeslagen NGSI-LD-entiteit naar CIRCULOOS publiceren?"],
    cr_overwrite_confirm: ["Existing remote entity may be overwritten.", "La entidad remota existente puede sobrescribirse.", "Een bestaande externe entiteit kan worden overschreven."],
    cr_no_overwrite: ["Existing remote entities will not be overwritten.", "No se sobrescribirán entidades remotas existentes.", "Bestaande externe entiteiten worden niet overschreven."],
    cr_regenerate_confirm: ["Regenerate the existing local Wood payload? Its URN is preserved; this does not update the remote entity.", "¿Regenerar el Wood local? Se conserva su URN; no se actualiza la entidad remota.", "Bestaande lokale Wood-payload opnieuw genereren? De URN blijft gelijk; de externe entiteit wordt niet bijgewerkt."],
    cr_wood_ready: ["Local Wood payload prepared", "Payload Wood local preparado", "Lokale Wood-payload voorbereid"],
    cr_ad_ready: ["Local advertisement saved", "Anuncio local guardado", "Lokale advertentie opgeslagen"],
    cr_verified: ["Publication verified", "Publicación verificada", "Publicatie geverifieerd"],
    cr_validation: ["Complete the required fields with valid values.", "Completa los campos obligatorios con valores válidos.", "Vul de verplichte velden in met geldige waarden."],
    cr_json_copied: ["JSON copied.", "JSON copiado.", "JSON gekopieerd."],
    cr_copy_failed: ["Copy failed. Select and copy the JSON manually.", "No se pudo copiar. Selecciona y copia el JSON manualmente.", "Kopiëren mislukt. Selecteer en kopieer de JSON handmatig."],
    cr_local_storage_failed: ["Locks are available for this page only: browser storage is unavailable.", "Los bloqueos solo se conservan en esta página: almacenamiento no disponible.", "Vergrendelingen gelden alleen voor deze pagina: browseropslag niet beschikbaar."],
    cr_taxonomy_hint: ["Use the actual RAMP classification values; no category codes are inferred by the app.", "Usa los valores reales de clasificación RAMP; la aplicación no deduce códigos.", "Gebruik de echte RAMP-classificatiewaarden; de app leidt geen codes af."],
    cr_hint: ["CIRCULOOS-RAMP · Saved entities only · Publication is manual", "CIRCULOOS-RAMP · Solo entidades guardadas · Publicación manual", "CIRCULOOS-RAMP · Alleen opgeslagen entiteiten · Handmatige publicatie"],
  };
  for (const [key, values] of Object.entries(messages)) {
    ["en", "es", "nl"].forEach((code, index) => { I18N[code][key] = values[index]; });
  }

  // Existing RampAdDetails fields, not another NGSI-LD mapper.
  const GROUPS = [
    { key: "cr_basic", open: true, fields: [
      { name: "title", key: "cr_title", required: true, wide: true },
      { name: "description", key: "cr_description", required: true, type: "textarea", wide: true },
    ] },
    { key: "cr_classification", note: "cr_taxonomy_hint", fields: [
      { name: "material_type_l0", key: "cr_l0", required: true },
      { name: "material_type_l1", key: "cr_l1", required: true },
      { name: "material_to_sell_or_buy", key: "cr_category", required: true, wide: true },
    ] },
    { key: "cr_commercial", fields: [
      { name: "available_from", key: "cr_available", required: true, type: "date" },
      { name: "price", key: "cr_price", required: true, type: "number" },
      { name: "image_url", key: "cr_image", wide: true },
    ] },
    { key: "cr_advanced", fields: [
      { name: "owner_urn", key: "cr_owner", wide: true, advanced: true },
      { name: "production_facility_urn", key: "cr_facility", wide: true, advanced: true },
      { name: "country_code", key: "cr_country", advanced: true },
      { name: "ad_type", key: "cr_ad_type", choices: [["Sell", "cr_sell"], ["Buy", "cr_buy"]], advanced: true },
      { name: "ad_status", key: "cr_ad_status", advanced: true },
      { name: "physical_form", key: "cr_form", choices: [["bySurface", null]], advanced: true },
    ] },
  ];
  const FIELDS = GROUPS.flatMap(group => group.fields);
  const inputs = new Map(), fieldButtons = new Map(), groups = new Map();
  const selectSignatures = new WeakMap();
  let api = null, active = false, initialized = false, busy = false, polling = false;
  let timer = null, generation = 0;
  let snapshot = { session_id: null, selection: null, mapping: null, mapping_error: null };
  let workspaceData = { workspaces: [], last_workspace: null }, entryData = { entries: [], latest_entry: null };
  let defaults = {}, locks = {}, draftDirty = false, editing = null, draftMaterialId = null;
  let adSequence = null, previewJson = null, refreshError = null;
  let scopeRequest = 0, selectInteractionUntil = 0;

  const t = key => api?.t(key) || I18N.en[key] || key;
  const selection = () => snapshot.selection;
  const materialId = () => selection()?.selected_material_id || null;
  const capture = () => selection()?.captures?.find(item => item.entity_id === selection()?.selected_entity_id) || null;
  const material = () => capture()?.materials?.find(item => item.material_id === materialId()) || null;
  const ads = () => snapshot.mapping?.advertisements || [];
  const selectedAd = () => ads().find(item => Number(item.sequence) === adSequence) || null;
  const adLabel = sequence => `AD-${String(sequence).padStart(3, "0")}`;
  const isLocked = name => Object.hasOwn(locks, name);
  const hasDraft = () => draftDirty || editing !== null;
  const validColor = value => typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value);

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function labelNode(tag, cls, key) {
    const node = el(tag, cls, t(key));
    node.dataset.i18n = key;
    return node;
  }

  function message(text, kind = "") {
    const node = $("crMessage");
    node.textContent = text || "";
    node.classList.toggle("is-error", kind === "error");
    node.classList.toggle("is-success", kind === "success");
  }

  async function request(url, body) {
    const response = await fetch(url, body === undefined ? { cache: "no-store" } : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    });
    let parsed = true;
    const data = await response.json().catch(() => { parsed = false; return null; });
    if (!response.ok) {
      const detail = data?.detail;
      const text = Array.isArray(detail)
        ? detail.map(item => `${(item.loc || []).slice(1).join(".")}: ${item.msg || "Invalid value"}`).join("; ")
        : typeof detail === "string" ? detail : `HTTP ${response.status}`;
      throw new Error(text);
    }
    if (!parsed) throw new Error("Invalid CIRCULOOS response.");
    return data;
  }

  function setOptions(node, options, value, placeholder = null) {
    const entries = placeholder === null ? options : [["", placeholder], ...options];
    const signature = JSON.stringify(entries);
    if (selectSignatures.get(node) !== signature) {
      node.replaceChildren(...entries.map(([key, text]) => {
        const opt = el("option", "", text);
        opt.value = String(key);
        return opt;
      }));
      selectSignatures.set(node, signature);
    }
    const next = value === null || value === undefined ? "" : String(value);
    if (node.value !== next) node.value = next;
  }

  function statusLabel(status) {
    if (status === "published") return t("cr_published");
    if (status === "local_only") return t("cr_local_only");
    return status || t("cr_not_prepared");
  }

  // ----------------------------------------------------------
  // Reusable advertisement form and lock defaults
  // ----------------------------------------------------------

  function loadLocks() {
    try {
      const saved = JSON.parse(localStorage.getItem(LOCK_KEY) || "{}");
      if (saved && typeof saved === "object" && !Array.isArray(saved)) {
        for (const field of FIELDS) {
          if (typeof saved[field.name] === "string") locks[field.name] = saved[field.name];
        }
      }
    } catch (_) { /* A fresh page can still use in-memory locks. */ }
  }

  function saveLocks() {
    try { localStorage.setItem(LOCK_KEY, JSON.stringify(locks)); }
    catch (_) { message(t("cr_local_storage_failed"), "error"); }
  }

  function lockIcon(locked) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("class", "ico");
    svg.setAttribute("aria-hidden", "true");
    const rect = document.createElementNS(svg.namespaceURI, "rect");
    rect.setAttribute("x", "5"); rect.setAttribute("y", "11");
    rect.setAttribute("width", "14"); rect.setAttribute("height", "10");
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.setAttribute("d", locked ? "M8 11V7a4 4 0 0 1 8 0v4" : "M8 11V7a4 4 0 0 1 7.6-1.7");
    svg.append(rect, path);
    return svg;
  }

  function makeForm() {
    const root = $("crFormGroups");
    for (const group of GROUPS) {
      const section = el("details", "settings-fold ew-cr-form-group");
      section.open = !!group.open;
      const summary = el("summary");
      const count = el("span", "ew-cr-count");
      summary.append(labelNode("span", "", group.key), count);
      const content = el("div", "settings-fold-content");
      const tools = el("div", "ew-cr-group-tools");
      const hint = el("span", "ew-cr-note");
      const toggle = el("button", "btn-ghost btn-sm settings-lock-button");
      toggle.type = "button";
      toggle.addEventListener("click", () => toggleGroup(group));
      tools.append(hint, toggle);
      content.append(tools);
      if (group.note) content.append(labelNode("p", "ew-cr-note", group.note));
      const grid = el("div", "ew-cr-field-grid");
      for (const field of group.fields) {
        const container = el("div", `field${field.wide ? " ew-cr-field-wide" : ""}`);
        const label = labelNode("label", "", field.key);
        label.htmlFor = `crField_${field.name}`;
        let input;
        if (field.choices) {
          input = el("select");
          for (const [value, key] of field.choices) {
            const opt = key ? labelNode("option", "", key) : el("option", "", value);
            opt.value = value;
            input.append(opt);
          }
        } else if (field.type === "textarea") {
          input = el("textarea");
          input.rows = 2;
        } else {
          input = el("input");
          input.type = field.type || "text";
          if (field.type === "number") { input.min = "0"; input.step = "any"; }
        }
        input.id = `crField_${field.name}`;
        input.name = field.name;
        input.autocomplete = "off";
        input.required = !!field.required;
        const lock = el("button", "btn-ghost ew-cr-lock settings-lock-button");
        lock.type = "button";
        lock.dataset.crLock = field.name;
        lock.addEventListener("click", () => toggleField(field));
        input.addEventListener("input", () => {
          input.removeAttribute("aria-invalid");
          draftDirty = true;
          draftMaterialId = draftMaterialId || materialId();
          renderDraft();
          renderLocks();
        });
        // Select controls may dispatch change without input on some browsers.
        if (field.choices) input.addEventListener("change", () => {
          draftDirty = true;
          draftMaterialId = draftMaterialId || materialId();
          renderDraft(); renderLocks();
        });
        const row = el("div", "ew-cr-input-row");
        row.append(input, lock);
        container.append(label, row);
        grid.append(container);
        inputs.set(field.name, input);
        fieldButtons.set(field.name, lock);
      }
      content.append(grid);
      section.append(summary, content);
      root.append(section);
      groups.set(group.key, { section, count, toggle, hint });
    }
  }

  function toggleField(field) {
    if (busy || editing) return;
    if (isLocked(field.name)) delete locks[field.name];
    else locks[field.name] = inputs.get(field.name).value;
    saveLocks(); renderLocks(); renderDraft();
  }

  function toggleGroup(group) {
    if (busy || editing) return;
    const all = group.fields.every(field => isLocked(field.name));
    for (const field of group.fields) {
      if (all) delete locks[field.name];
      else if (!isLocked(field.name)) locks[field.name] = inputs.get(field.name).value;
    }
    saveLocks(); renderLocks(); renderDraft();
  }

  function renderLocks() {
    for (const field of FIELDS) {
      const input = inputs.get(field.name), button = fieldButtons.get(field.name);
      if (!input || !button) continue;
      const locked = !editing && isLocked(field.name);
      input.disabled = busy || locked;
      button.disabled = busy || !!editing;
      const text = `${t(locked ? "cr_unlock" : "cr_lock")} · ${t(field.key)}`;
      button.title = text;
      button.setAttribute("aria-label", text);
      button.setAttribute("aria-pressed", String(locked));
      // Do not rebuild the button's SVG while the input has focus.
      if (button.dataset.lockState !== String(locked)) {
        button.replaceChildren(lockIcon(locked));
        button.dataset.lockState = String(locked);
      }
    }
    for (const group of GROUPS) {
      const controls = groups.get(group.key);
      if (!controls) continue;
      const required = group.fields.filter(field => field.required);
      const complete = required.filter(field => inputs.get(field.name).value.trim() !== "").length;
      const locked = editing ? 0 : group.fields.filter(field => isLocked(field.name)).length;
      controls.count.textContent = [required.length ? `${complete}/${required.length} ${t("cr_required")}` : "", `${locked}/${group.fields.length} ${t("cr_lock_count")}`].filter(Boolean).join(" · ");
      const all = locked === group.fields.length;
      controls.toggle.textContent = t(all ? "cr_unlock_all" : "cr_lock_all");
      controls.toggle.setAttribute("aria-pressed", String(all));
      controls.toggle.disabled = busy || !!editing;
      controls.hint.textContent = t(editing ? "cr_lock_edit" : "cr_lock_note");
    }
  }

  function resetDraft() {
    editing = null;
    draftDirty = false;
    draftMaterialId = null;
    for (const field of FIELDS) {
      const input = inputs.get(field.name);
      if (!input) continue;
      let value = isLocked(field.name) ? locks[field.name] : defaults[field.name] ?? "";
      if (field.choices && !field.choices.some(([key]) => key === value)) {
        value = field.choices[0][0];
        if (isLocked(field.name)) locks[field.name] = value;
      }
      input.value = String(value);
      input.removeAttribute("aria-invalid");
    }
    renderDraft(); renderLocks();
  }

  function renderDraft() {
    const note = $("crDraftNote");
    const pinned = hasDraft() && (draftMaterialId || materialId());
    note.classList.toggle("hidden", !pinned);
    note.textContent = pinned ? `${t("cr_draft_for")} ${draftMaterialId || materialId()}` + (selection()?.entity_mode === "latest" ? ` · ${t("cr_follow_paused")}` : "") : "";
    $("crEditorMode").textContent = editing ? `${t("cr_editing")} ${adLabel(editing.sequence)}` : t("cr_new");
    $("crLockHint").textContent = t(editing ? "cr_edit_lock_hint" : "cr_lock_hint");
    $("crSaveAd").textContent = t(editing ? "cr_update_ad" : "cr_create_ad");
    const canSave = !!materialId() && !!snapshot.mapping?.wood?.payload_path && !snapshot.mapping_error && !capture()?.legacy_mapping_conflict;
    $("crSaveAd").disabled = busy || !canSave || (editing && editing.material_id !== materialId());
    $("crNewAd").disabled = busy;
    renderSelectionNote();
  }

  function canDiscard() {
    return !hasDraft() || window.confirm(t("cr_discard"));
  }

  function readDetails() {
    const details = {};
    let invalid = null;
    for (const field of FIELDS) {
      const input = inputs.get(field.name);
      const value = input.value.trim();
      const bad = (field.required && !value) || (field.type === "number" && (!value || !Number.isFinite(Number(value)) || Number(value) < 0))
        || (field.type === "date" && value && !/^\d{4}-\d{2}-\d{2}$/.test(value));
      input.toggleAttribute("aria-invalid", bad);
      if (bad) {
        input.setAttribute("aria-invalid", "true");
        input.closest("details").open = true;
        invalid = invalid || field;
      }
      if (field.advanced && !value) continue;
      details[field.name] = field.type === "number" ? Number(value) : value;
    }
    if (invalid) {
      const input = inputs.get(invalid.name);
      (input.disabled ? fieldButtons.get(invalid.name) : input).focus();
      message(`${t("cr_validation")} ${t(invalid.key)}`, "error");
      return null;
    }
    return details;
  }

  function loadSavedAdvertisement(result, target) {
    // Decode the existing mapper's properties solely for the editor.
    // The adapter still owns all output mapping and relationships.
    const entity = result.payload[0];
    const properties = {
      title: "materialAdTitle", description: "materialDescription",
      material_type_l0: "materialTypeL0", material_type_l1: "materialTypeL1",
      material_to_sell_or_buy: "materialToSellOrBuy", available_from: "availableFrom",
      price: "materialPrice", image_url: "imageURL", country_code: "CountryCode",
      ad_type: "materialAdType", ad_status: "materialAdStatus", physical_form: "physicalFormCategory",
    };
    editing = { material_id: target.material_id, sequence: target.sequence };
    draftMaterialId = target.material_id;
    draftDirty = false;
    for (const field of FIELDS) {
      const value = field.name === "owner_urn" ? entity.ownedBy?.object
        : field.name === "production_facility_urn" ? entity.productionFacility?.object
        : entity[properties[field.name]]?.value;
      const input = inputs.get(field.name);
      input.value = value === undefined || value === null ? "" : String(value);
      input.removeAttribute("aria-invalid");
    }
    $("crEditorPanel").open = true;
    renderDraft(); renderLocks();
  }

  // ----------------------------------------------------------
  // Scope discovery (existing workspace routes)
  // ----------------------------------------------------------

  function chosenWorkspace() {
    return $("crWorkspaceMode").value === "last" ? workspaceData.last_workspace : $("crWorkspace").value || null;
  }
  function chosenEntry() {
    return $("crEntryMode").value === "latest" ? entryData.latest_entry : $("crEntry").value || null;
  }

  function renderScope() {
    const ws = chosenWorkspace(), entry = chosenEntry();
    setOptions($("crWorkspace"), workspaceData.workspaces.map(name => [name, name]), ws, t("cr_no_options"));
    setOptions($("crEntry"), entryData.entries.map(name => [name, name]), entry, t("cr_no_options"));
    $("crWorkspaceMode").disabled = busy;
    $("crWorkspace").disabled = busy || $("crWorkspaceMode").value !== "existing" || !workspaceData.workspaces.length;
    $("crEntryMode").disabled = busy;
    $("crEntry").disabled = busy || $("crEntryMode").value !== "existing" || !entryData.entries.length;
    ["crRefreshScope", "crIncludeThickness", "crIncludeContext", "crAllowLive", "crTenant"].forEach(id => { $(id).disabled = busy; });
    $("crOpen").disabled = busy || !ws || !entry || !$("crTenant").value.trim();
    $("crClose").disabled = busy || !snapshot.session_id;
    const s = selection();
    $("crActiveScope").textContent = s ? `${s.workspace_name} / ${s.entry_name}\n${s.tenant}` : t("cr_no_session");
    $("crSessionMode").textContent = t(s?.allow_live ? "cr_live" : "cr_offline");
    $("crSessionMode").classList.toggle("is-live", !!s?.allow_live);
  }

  async function loadEntries(workspace, preferred = null) {
    const requestId = ++scopeRequest;
    entryData = { entries: [], latest_entry: null };
    renderScope();
    if (!workspace) return;
    const data = await request(`/api/system/workspaces/${encodeURIComponent(workspace)}/sensing-entries`);
    if (requestId !== scopeRequest || workspace !== chosenWorkspace()) return;
    entryData = data;
    if ($("crEntryMode").value === "existing") {
      setOptions($("crEntry"), data.entries.map(name => [name, name]), data.entries.includes(preferred) ? preferred : data.latest_entry || data.entries[0] || "", t("cr_no_options"));
    }
    renderScope();
  }

  async function loadScopes(preferredWorkspace = null, preferredEntry = null) {
    workspaceData = await request("/api/system/workspaces");
    if ($("crWorkspaceMode").value === "existing") {
      const preferred = preferredWorkspace || $("crWorkspace").value;
      setOptions($("crWorkspace"), workspaceData.workspaces.map(name => [name, name]), workspaceData.workspaces.includes(preferred) ? preferred : workspaceData.last_workspace || workspaceData.workspaces[0] || "", t("cr_no_options"));
    }
    renderScope();
    await loadEntries(chosenWorkspace(), preferredEntry);
  }

  async function attachScope(s) {
    if (!s) return;
    $("crWorkspaceMode").value = "existing";
    $("crEntryMode").value = "existing";
    $("crAllowLive").checked = !!s.allow_live;
    $("crTenant").value = s.tenant || "";
    $("crIncludeThickness").checked = !!snapshot.session_options?.include_thickness;
    $("crIncludeContext").checked = !!snapshot.session_options?.include_context;
    await loadScopes(s.workspace_name, s.entry_name);
  }

  // ----------------------------------------------------------
  // Render the independent server snapshot
  // ----------------------------------------------------------

  function renderSelectionNote() {
    const s = selection();
    let note = !s ? t("cr_no_session") : !s.captures?.length ? t("cr_no_capture")
      : s.entity_mode === "latest" ? t(hasDraft() ? "cr_follow_paused" : "cr_following") : t("cr_fixed");
    if (refreshError) note += ` · ${refreshError}`;
    $("crSelectionNote").textContent = note;
  }

  function renderMeasurements() {
    const c = capture(), m = material();
    const info = $("crCaptureInfo");
    const stamp = c?.measurement_written_at ? new Date(c.measurement_written_at).toLocaleString(document.documentElement.lang || "en") : "—";
    info.textContent = c ? `${c.entity_id} · ${c.timber_count} ${t("cr_capture_count")}\n${t("cr_saved_at")}: ${stamp}\n${t("cr_availability")}: ${c.availability_status || "—"}` : "";
    const root = $("crMaterialInfo");
    if (!m) { root.replaceChildren(); return; }
    const fmt = (value, decimals, unit) => Number.isFinite(value) ? `${Number(value.toFixed(decimals))} ${unit}`.trim() : "—";
    const entries = [
      ["cr_length", fmt(m.length_mm, 2, "mm")], ["cr_width", fmt(m.width_mm, 2, "mm")],
      ["cr_thickness_mm", fmt(m.thickness_mm, 2, "mm")], ["cr_area", fmt(m.quantity_m2, 8, "m²")],
      ["cr_color", m.color_hex || "—"],
    ];
    root.replaceChildren();
    for (const [key, value] of entries) {
      const dd = el("dd", "", value);
      if (key === "cr_color" && validColor(value)) {
        const swatch = el("span", "ew-cr-color"); swatch.style.backgroundColor = value;
        dd.prepend(swatch);
      }
      root.append(el("dt", "", t(key)), dd);
    }
  }

  function render() {
    renderScope();
    const s = selection(), c = capture();
    const captures = s?.captures || [];
    const materials = c?.materials || [];
    $("crCaptureCount").textContent = String(captures.length);
    $("crEntityMode").value = s?.entity_mode || "latest";
    $("crEntityMode").disabled = busy || !s || !captures.length;
    setOptions($("crEntity"), captures.map(item => [item.entity_id, `${item.entity_id} · ${item.timber_count} ${t("cr_capture_count")}`]), s?.selected_entity_id, t("cr_no_capture"));
    $("crEntity").disabled = busy || !s || s.entity_mode !== "existing" || !captures.length;
    setOptions($("crMaterial"), materials.map(item => [item.material_id, item.material_id]), materialId(), t("cr_choose_material"));
    $("crMaterial").disabled = busy || !materials.length;
    $("crRefreshSelection").disabled = busy || !s;
    renderSelectionNote(); renderMeasurements();
    const skipped = s?.skipped_entities || [];
    $("crSkippedPanel").classList.toggle("hidden", !skipped.length);
    $("crSkippedCount").textContent = String(skipped.length);
    const skippedList = $("crSkippedList");
    const skippedSignature = JSON.stringify(skipped);
    if (skippedList.dataset.signature !== skippedSignature) {
      skippedList.replaceChildren(...skipped.map(item => {
        const node = el("div", "ew-cr-skipped-item");
        node.append(el("strong", "", item.entity_id), el("span", "", item.reason));
        return node;
      }));
      skippedList.dataset.signature = skippedSignature;
    }
    const wood = snapshot.mapping?.wood;
    const woodReady = !!wood?.payload_path;
    const canMap = !!materialId() && !snapshot.mapping_error && !c?.legacy_mapping_conflict;
    $("crWoodStatus").textContent = woodReady ? statusLabel(wood.status) : wood ? t("cr_missing_payload") : t("cr_not_prepared");
    $("crWoodUrn").textContent = wood?.urn || "—";
    $("crMappingNote").textContent = snapshot.mapping_error || (materialId() ? (woodReady ? "" : t("cr_not_prepared")) : t("cr_no_material"));
    $("crMappingNote").classList.toggle("is-error", !!snapshot.mapping_error);
    $("crPrepareWood").textContent = t(woodReady ? "cr_regenerate" : "cr_prepare");
    $("crPrepareWood").disabled = busy || !canMap;
    $("crPreviewWood").disabled = busy || !canMap || !woodReady;
    $("crPublishWood").disabled = busy || !canMap || !woodReady || !s?.allow_live || !$("crAllowLive").checked;
    const registry = snapshot.mapping ? JSON.stringify(snapshot.mapping, null, 2) : "—";
    if ($("crRegistry").textContent !== registry) $("crRegistry").textContent = registry;
    const availableAds = ads();
    if (!availableAds.some(ad => Number(ad.sequence) === adSequence)) adSequence = availableAds.length ? Number(availableAds[availableAds.length - 1].sequence) : null;
    $("crAdCount").textContent = String(availableAds.length);
    setOptions($("crAdvertisement"), availableAds.map(ad => [ad.sequence, `${adLabel(ad.sequence)} · ${ad.payload_path ? statusLabel(ad.status) : t("cr_missing_payload")}`]), adSequence, t("cr_no_ads"));
    $("crAdvertisement").disabled = busy || !availableAds.length;
    const ad = selectedAd();
    $("crAdUrn").textContent = ad?.urn || "—";
    $("crPreviewAd").disabled = busy || !canMap || !ad?.payload_path;
    $("crEditAd").disabled = busy || !canMap || !ad?.payload_path;
    $("crPublishAd").disabled = busy || !canMap || !ad?.payload_path || !s?.allow_live || !$("crAllowLive").checked;
    $("crOverwrite").disabled = busy || !s?.allow_live || !$("crAllowLive").checked || (!woodReady && !ad?.payload_path);
    $("crCopyJson").disabled = busy || !previewJson;
    renderDraft(); renderLocks();
  }

  function clearPreview() {
    previewJson = null;
    $("crPreviewLabel").textContent = "—";
    $("crPayload").textContent = "—";
    $("crCopyJson").disabled = true;
    $("crPayloadPanel").open = false;
  }

  function showPreview(label, data) {
    previewJson = JSON.stringify(data, null, 2);
    $("crPreviewLabel").textContent = label;
    $("crPayload").textContent = previewJson;
    $("crPayloadPanel").open = true;
    $("crCopyJson").disabled = busy;
  }

  function applySnapshot(next, { discard = false } = {}) {
    if (!next || !("selection" in next)) throw new Error("Invalid CIRCULOOS selection response.");
    const oldIdentity = `${snapshot.session_id}:${materialId()}`;
    snapshot = next;
    const changed = oldIdentity !== `${snapshot.session_id}:${materialId()}`;
    if (changed || discard) {
      resetDraft();
      adSequence = null;
      $("crOverwrite").checked = false;
      clearPreview();
    }
    refreshError = null;
    render();
  }

  // ----------------------------------------------------------
  // Explicit actions and passive latest-selection polling
  // ----------------------------------------------------------

  async function runAction(operation) {
    if (busy) return;
    generation++;
    busy = true;
    render();
    message(t("cr_loading"));
    try { await operation(); }
    catch (error) { message(error?.message || String(error), "error"); }
    finally { busy = false; render(); }
  }

  async function poll() {
    if (!active || !initialized || busy || polling || hasDraft()) return;
    // A focused selector must not suspend following indefinitely. Allow
    // a short grace period for native dropdown interaction instead.
    if (Date.now() < selectInteractionUntil) return;
    polling = true;
    const currentGeneration = generation;
    try {
      const data = await request(`${BASE}/status`);
      if (!active || busy || hasDraft() || currentGeneration !== generation) return;
      const sessionChanged = data.session_id !== snapshot.session_id;
      applySnapshot(data);
      if (sessionChanged) {
        if (data.selection) await attachScope(data.selection);
        else { $("crAllowLive").checked = false; render(); }
      }
    } catch (error) {
      if (currentGeneration === generation && !busy) {
        refreshError = error?.message || String(error);
        renderSelectionNote();
      }
    } finally { polling = false; }
  }

  function explicitTarget(kind = null, sequence = null) {
    if (!snapshot.session_id || !materialId()) throw new Error(t("cr_no_material"));
    const target = { session_id: snapshot.session_id, material_id: materialId() };
    if (kind) target.kind = kind;
    if (sequence !== null) target.sequence = sequence;
    return target;
  }

  async function refreshAfterAction(target) {
    try {
      if (hasDraft() && target.material_id === materialId() && target.session_id === snapshot.session_id) {
        // Refresh mapping only. A capture may have arrived while the
        // operator was editing; do not redirect or erase that draft.
        const mapping = await request(`${BASE}/mapping`, { session_id: target.session_id, material_id: target.material_id });
        snapshot = { ...snapshot, mapping, mapping_error: null };
        render();
      } else applySnapshot(await request(`${BASE}/status`));
    }
    catch (error) {
      // A completed mutation must not be reported as a failed mutation
      // merely because the subsequent status query was unavailable.
      refreshError = error?.message || String(error);
      renderSelectionNote();
    }
  }

  function openSession() {
    if (!canDiscard()) return;
    const live = $("crAllowLive").checked;
    if (live && !window.confirm(t("cr_live_confirm"))) return;
    const wsMode = $("crWorkspaceMode").value, entryMode = $("crEntryMode").value;
    const body = {
      expected_session_id: snapshot.session_id,
      workspace_mode: wsMode, workspace_name: wsMode === "existing" ? chosenWorkspace() : null,
      entry_mode: entryMode, entry_name: entryMode === "existing" ? chosenEntry() : null,
      include_thickness: $("crIncludeThickness").checked,
      include_context: $("crIncludeContext").checked,
      tenant: $("crTenant").value.trim(),
      allow_live: live, confirm_live: live,
    };
    runAction(async () => {
      const data = await request(`${BASE}/session/open`, body);
      applySnapshot(data, { discard: true });
      message(t("cr_session_opened"), "success");
    });
  }

  function selectEntity(mode, id = null) {
    if (!canDiscard()) { render(); return; }
    const body = { session_id: snapshot.session_id, mode, entity_id: mode === "existing" ? id : null };
    runAction(async () => {
      applySnapshot(await request(`${BASE}/selection/entity`, body), { discard: true });
      message("");
    });
  }

  function selectMaterial(id) {
    if (!id || !canDiscard()) { render(); return; }
    const body = { session_id: snapshot.session_id, material_id: id };
    runAction(async () => {
      applySnapshot(await request(`${BASE}/selection/material`, body), { discard: true });
      message("");
    });
  }

  function prepareWood() {
    if (snapshot.mapping?.wood?.payload_path && !window.confirm(t("cr_regenerate_confirm"))) return;
    const target = explicitTarget();
    runAction(async () => {
      const result = await request(`${BASE}/wood/prepare`, target);
      await refreshAfterAction(target);
      showPreview(result.wood_urn, result);
      message(`${t("cr_wood_ready")}: ${target.material_id}`, "success");
    });
  }

  function preview(kind, edit = false) {
    if (edit && !canDiscard()) return;
    const target = explicitTarget(kind, kind === "advertisement" ? adSequence : null);
    runAction(async () => {
      const result = await request(`${BASE}/preview`, target);
      if (edit) loadSavedAdvertisement(result, target);
      showPreview(result.urn, result.payload);
      message("");
    });
  }

  function saveAdvertisement(event) {
    event.preventDefault();
    if (busy || $("crSaveAd").disabled) return;
    const details = readDetails();
    if (!details) return;
    const target = explicitTarget();
    if (editing && (editing.material_id !== target.material_id || editing.sequence === null)) {
      message(t("cr_no_material"), "error"); return;
    }
    if (draftMaterialId && draftMaterialId !== target.material_id) {
      message(t("cr_no_material"), "error"); return;
    }
    const sequence = editing?.sequence ?? null;
    runAction(async () => {
      const result = await request(`${BASE}/advertisement/save`, { ...target, sequence, details });
      resetDraft();
      adSequence = Number(result.sequence);
      await refreshAfterAction(target);
      showPreview(result.advertisement_urn, result);
      message(`${t("cr_ad_ready")}: ${result.advertisement_urn}`, "success");
    });
  }

  function publish(kind) {
    if (!selection()?.allow_live || !$("crAllowLive").checked) return;
    const target = explicitTarget(kind, kind === "advertisement" ? adSequence : null);
    const overwrite = $("crOverwrite").checked;
    // Overwrite is never retained, including when confirmation is cancelled.
    $("crOverwrite").checked = false;
    runAction(async () => {
      const preview = await request(`${BASE}/preview`, target);
      showPreview(preview.urn, preview.payload);
      const entity = preview.payload[0];
      const title = entity.materialAdTitle?.value || "";
      const quantity = entity.materialQuantity || entity.quantity;
      const description = [t("cr_publish_confirm"), preview.urn, preview.tenant, title,
        quantity ? `${t("cr_area")}: ${quantity.value} ${quantity.unitCode || ""}` : "",
        t(overwrite ? "cr_overwrite_confirm" : "cr_no_overwrite"), t("cr_publish_note")].filter(Boolean).join("\n\n");
      if (!window.confirm(description)) { message(""); return; }
      const result = await request(`${BASE}/publish`, {
        ...target, confirm: true, overwrite,
        expected_urn: preview.urn, expected_digest: preview.payload_digest,
      });
      await refreshAfterAction(target);
      showPreview(result.urn, result);
      message(`${t("cr_verified")}: ${result.urn}`, "success");
    });
  }

  async function initialize() {
    if (initialized || busy) return;
    await runAction(async () => {
      const data = await request(`${BASE}/defaults`);
      defaults = data.advertisement || {};
      $("crTenant").value = data.tenant || "";
      if (!hasDraft()) resetDraft();
      const current = await request(`${BASE}/status`);
      applySnapshot(current);
      if (current.selection) await attachScope(current.selection);
      else await loadScopes();
      initialized = true;
      message("");
    });
  }

  function setActive(value) {
    if (!api) return;
    active = !!value;
    clearInterval(timer); timer = null;
    if (active) {
      if (!initialized) initialize();
      else poll();
      timer = setInterval(poll, 1000);
    }
  }

  function bind(config) {
    if (api) return;
    api = config;
    loadLocks(); makeForm(); resetDraft();
    $("crRefreshScope").addEventListener("click", () => {
      if (!initialized) { initialize(); return; }
      const ws = chosenWorkspace(), entry = chosenEntry();
      runAction(async () => { await loadScopes(ws, entry); message(""); });
    });
    $("crWorkspaceMode").addEventListener("change", () => {
      if ($("crWorkspaceMode").value === "existing" && !$("crWorkspace").value) {
        $("crWorkspace").value = workspaceData.last_workspace || workspaceData.workspaces[0] || "";
      }
      const ws = chosenWorkspace();
      runAction(async () => { await loadEntries(ws); message(""); });
    });
    $("crWorkspace").addEventListener("change", () => {
      const ws = chosenWorkspace();
      runAction(async () => { await loadEntries(ws); message(""); });
    });
    $("crEntryMode").addEventListener("change", () => {
      if ($("crEntryMode").value === "existing" && !$("crEntry").value) $("crEntry").value = entryData.latest_entry || entryData.entries[0] || "";
      renderScope();
    });
    $("crEntry").addEventListener("change", renderScope);
    $("crTenant").addEventListener("input", renderScope);
    $("crAllowLive").addEventListener("change", () => {
      if (!$("crAllowLive").checked) $("crOverwrite").checked = false;
      render();
    });
    ["crEntityMode", "crEntity", "crMaterial", "crAdvertisement"].forEach(id => {
      ["pointerdown", "keydown", "change"].forEach(event => $(id).addEventListener(event, () => { selectInteractionUntil = Date.now() + 1800; }));
    });
    $("crOpen").addEventListener("click", openSession);
    $("crClose").addEventListener("click", () => {
      if (!canDiscard()) return;
      const body = { session_id: snapshot.session_id };
      runAction(async () => {
        applySnapshot(await request(`${BASE}/session/close`, body), { discard: true });
        $("crAllowLive").checked = false;
        message(t("cr_session_closed"), "success");
      });
    });
    $("crEntityMode").addEventListener("change", () => {
      const mode = $("crEntityMode").value;
      const id = mode === "existing" ? selection()?.selected_entity_id || selection()?.captures?.[0]?.entity_id : null;
      if (mode === "existing" && !id) { render(); return; }
      selectEntity(mode, id);
    });
    $("crEntity").addEventListener("change", () => {
      const id = $("crEntity").value;
      if (id) selectEntity("existing", id); else render();
    });
    $("crMaterial").addEventListener("change", () => selectMaterial($("crMaterial").value));
    $("crRefreshSelection").addEventListener("click", () => {
      if (!canDiscard()) return;
      runAction(async () => { applySnapshot(await request(`${BASE}/status`), { discard: true }); message(""); });
    });
    $("crPrepareWood").addEventListener("click", prepareWood);
    $("crPreviewWood").addEventListener("click", () => preview("wood"));
    $("crPublishWood").addEventListener("click", () => publish("wood"));
    $("crAdvertisement").addEventListener("change", () => {
      const value = $("crAdvertisement").value;
      adSequence = value ? Number(value) : null;
      // Changing the dropdown does not redirect an in-progress edit.
      $("crOverwrite").checked = false;
      clearPreview(); render();
    });
    $("crPreviewAd").addEventListener("click", () => preview("advertisement"));
    $("crEditAd").addEventListener("click", () => preview("advertisement", true));
    $("crPublishAd").addEventListener("click", () => publish("advertisement"));
    $("crNewAd").addEventListener("click", () => {
      if (!canDiscard()) return;
      resetDraft(); render(); poll();
    });
    $("crAdForm").addEventListener("submit", saveAdvertisement);
    $("crCopyJson").addEventListener("click", async () => {
      if (!previewJson) return;
      try { await navigator.clipboard.writeText(previewJson); message(t("cr_json_copied"), "success"); }
      catch (_) { message(t("cr_copy_failed"), "error"); }
    });
    render();
  }

  function setLanguage() { if (api) render(); }
  window.eWoodXCirculoosPanel = Object.freeze({ i18n: I18N, bind, setActive, setLanguage });
})();
