/* eWoodX — workspace-space renderer for the effective Python projection payload.
 * No DXF/PDF style resolution, placement, clipping, or projector calibration here.
 * Manual projector-pixel styles are represented in CSS screen pixels; metric
 * styles are drawn in workspace mm. This is not a calibrated framebuffer.
 */
(() => {
  "use strict";
  const LIMIT = { objects: 4096, points: 20000, segments: 20000, hatch: 4096, coord: 1e6 };
  const list = (v) => Array.isArray(v) ? v : [];
  const number = (v, fallback, min = -Infinity, max = Infinity) =>
    typeof v === "number" && Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : fallback;
  const point = (p) => Array.isArray(p) && p.length >= 2 &&
    [p[0], p[1]].every(v => typeof v === "number" && Number.isFinite(v) && Math.abs(v) <= LIMIT.coord);
  const path = (p, min = 2) => Array.isArray(p) && p.length >= min &&
    p.length <= LIMIT.points && p.every(point);
  const mod = (x, n) => ((x % n) + n) % n;
  const rad = (v) => v * Math.PI / 180;

  function rgb(value, fallback = "#FFFFFF") {
    if (typeof value === "string" && /^#[\da-f]{6}$/i.test(value)) return value;
    if (Array.isArray(value) && value.length >= 3 && value.slice(0, 3).every(Number.isFinite)) {
      return `rgb(${value.slice(0, 3).map(v => Math.round(number(v, 0, 0, 255))).join(",")})`;
    }
    if (value && typeof value === "object" && [value.r, value.g, value.b].every(Number.isFinite)) {
      return rgb([value.r, value.g, value.b], fallback);
    }
    return fallback;
  }

  function withContext(ctx, fn) {
    ctx.save();
    try { fn(); } finally { ctx.restore(); }
  }

  function trace(ctx, points, closed = false) {
    ctx.moveTo(points[0][0], points[0][1]);
    for (let i = 1; i < points.length; ++i) ctx.lineTo(points[i][0], points[i][1]);
    if (closed) ctx.closePath();
  }

  function widthMm(style, scale) {
    const width = number(style.line_width_mm, 0, 0, 1000);
    return width > 0 ? width : number(style.line_width_px, 2, 1, 64) / scale;
  }

  function stroke(ctx, points, style, scale, closed = false) {
    if (!path(points)) return;
    const width = widthMm(style, scale);
    const lineStyle = style.line_style || "solid";
    withContext(ctx, () => {
      ctx.strokeStyle = ctx.fillStyle = rgb(style.color);
      ctx.lineWidth = width;
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
      ctx.setLineDash([]);
      ctx.lineDashOffset = 0;
      if (lineStyle === "dotted") {
        const spacing = number(style.dot_spacing_mm, 6, 0.1, LIMIT.coord);
        const phase = mod(number(style.dot_phase_mm, 0), spacing);
        let next = phase < 1e-8 ? 0 : spacing - phase;
        let total = 0, count = 0;
        const pts = closed ? [...points, points[0]] : points;
        // Match native point spacing along the full polyline, not per vertex.
        ctx.beginPath();
        for (let i = 1; i < pts.length && count < LIMIT.segments; i++) {
          const a = pts[i - 1], b = pts[i];
          const dx = b[0] - a[0], dy = b[1] - a[1];
          const len = Math.hypot(dx, dy);
          if (len <= 1e-8) continue;
          while (next <= total + len + 1e-8 && count < LIMIT.segments) {
            const f = Math.max(0, Math.min(1, (next - total) / len));
            const x = a[0] + dx * f, y = a[1] + dy * f;
            const r = style.line_width_mm > 0 ? width / 2 : Math.max(1, Math.round(number(style.line_width_px, 2) / 2)) / scale;
            ctx.moveTo(x + r, y);
            ctx.arc(x, y, r, 0, Math.PI * 2);
            next += spacing;
            ++count;
          }
          total += len;
        }
        ctx.fill();
        return;
      }
      if (lineStyle === "dashed") {
        let dash = list(style.dash_pattern_mm);
        if (!dash.length) dash = [12, 6];
        if (dash.length > 32 || !dash.every(v => Number.isFinite(v) && v >= 0.1 && v <= LIMIT.coord)) return;
        if (dash.length % 2) dash = [...dash, ...dash];
        const cycle = dash.reduce((a, b) => a + b, 0);
        const len = points.slice(1).reduce((a, p, i) => a + Math.hypot(p[0] - points[i][0], p[1] - points[i][1]), 0) +
          (closed ? Math.hypot(points[0][0] - points.at(-1)[0], points[0][1] - points.at(-1)[1]) : 0);
        if (len / cycle * dash.length > LIMIT.segments) return;
        ctx.setLineDash(dash);
        ctx.lineDashOffset = mod(number(style.dash_phase_mm, 0), cycle);
      } else if (lineStyle !== "solid") {
        return;
      }
      ctx.beginPath();
      trace(ctx, points, closed);
      ctx.stroke();
    });
  }

  function ringsOf(item) {
    if (!path(item.points_mm, 3)) return [];
    const holes = list(item.holes_mm);
    if (!holes.every(h => path(h, 3))) return [];
    const rings = [item.points_mm, ...holes];
    return rings.reduce((n, r) => n + r.length, 0) <= LIMIT.points ? rings : [];
  }

  function traceRings(ctx, rings) {
    ctx.beginPath();
    rings.forEach(r => trace(ctx, r, true));
  }

  function hatch(ctx, rings, fill, style, scale, angle) {
    const a = rad(angle), dx = Math.cos(a), dy = Math.sin(a), nx = -dy, ny = dx;
    let u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity;
    let edges = 0;
    rings.forEach(r => {
      edges += r.length;
      r.forEach(([x, y]) => {
        const u = x * dx + y * dy, v = x * nx + y * ny;
        u0 = Math.min(u0, u); u1 = Math.max(u1, u);
        v0 = Math.min(v0, v); v1 = Math.max(v1, v);
      });
    });
    const step = number(fill.spacing_mm, 12, 0.1, LIMIT.coord);
    const phase = mod(number(fill.phase_mm, 0), step);
    const start = Math.ceil((v0 - phase) / step), end = Math.floor((v1 - phase) / step);
    if (end - start + 1 > LIMIT.hatch || (end - start + 1) * edges > 2000000) return;
    withContext(ctx, () => {
      traceRings(ctx, rings);
      ctx.clip("evenodd");
      ctx.strokeStyle = rgb(fill.color, rgb(style.color));
      ctx.globalAlpha *= number(fill.opacity, 1, 0, 1);
      ctx.lineWidth = number(fill.line_width_px, 1, 1, 64) / scale;
      ctx.setLineDash([]);
      ctx.beginPath();
      for (let i = start; i <= end; i++) {
        const v = phase + i * step;
        ctx.moveTo(dx * u0 + nx * v, dy * u0 + ny * v);
        ctx.lineTo(dx * u1 + nx * v, dy * u1 + ny * v);
      }
      ctx.stroke();
    });
  }

  function polygon(ctx, item, style, scale) {
    const rings = ringsOf(item);
    if (!rings.length) return;
    const fill = style.fill || {};
    if (fill.type === "solid") {
      withContext(ctx, () => {
        traceRings(ctx, rings);
        ctx.fillStyle = rgb(fill.color, rgb(style.color));
        ctx.globalAlpha *= number(fill.opacity, 1, 0, 1);
        ctx.fill("evenodd");
      });
    } else if (fill.type === "hatch" || fill.type === "crosshatch") {
      const a = number(fill.angle_deg, 45);
      hatch(ctx, rings, fill, style, scale, a);
      if (fill.type === "crosshatch") hatch(ctx, rings, fill, style, scale, a + 90);
    }
    if (style.show_outline !== false) rings.forEach(r => stroke(ctx, r, style, scale, true));
  }

  function marker(ctx, position, style, scale) {
    if (!point(position)) return;
    const [x, y] = position;
    const r = number(style.radius_px, 5, 1, 128) / scale;
    withContext(ctx, () => {
      ctx.strokeStyle = ctx.fillStyle = rgb(style.color);
      ctx.lineWidth = number(style.line_width_px, 2, 1, 64) / scale;
      ctx.setLineDash([]);
      ctx.beginPath();
      switch (style.marker || "circle") {
        case "dot": ctx.arc(x, y, r, 0, 2 * Math.PI); ctx.fill(); return;
        case "circle": ctx.arc(x, y, r, 0, 2 * Math.PI); break;
        case "circle_cross":
          ctx.arc(x, y, r, 0, 2 * Math.PI);
          ctx.moveTo(x - r, y); ctx.lineTo(x + r, y);
          ctx.moveTo(x, y - r); ctx.lineTo(x, y + r); break;
        case "cross":
          ctx.moveTo(x - r, y); ctx.lineTo(x + r, y);
          ctx.moveTo(x, y - r); ctx.lineTo(x, y + r); break;
        case "x":
          ctx.moveTo(x - r, y - r); ctx.lineTo(x + r, y + r);
          ctx.moveTo(x + r, y - r); ctx.lineTo(x - r, y + r); break;
        case "square": ctx.rect(x - r, y - r, r * 2, r * 2); break;
        case "diamond": trace(ctx, [[x, y - r], [x + r, y], [x, y + r], [x - r, y]], true); break;
        default: return;
      }
      ctx.stroke();
    });
  }

  function label(ctx, position, value, style, scale) {
    if (!point(position) || value == null || String(value).length === 0) return;
    const text = String(value).slice(0, 256);
    const physical = number(style.text_height_mm, 0, 0, 1000);
    const capHeight = physical > 0 ? physical : 21 * number(style.font_scale, 0.6, 0.1, 10) / scale;
    withContext(ctx, () => {
      ctx.translate(position[0], position[1]);
      if (physical > 0) ctx.rotate(rad(number(style.rotation_deg, 0)));
      // All Design canvases now draw in +Y-up world coordinates.
      // Convert glyph-local +Y down, preserving explicit source reflection.
      const mirrored = physical > 0 && style.coordinate_system === "y_up" && style.mirrored;
      ctx.scale(1, mirrored ? 1 : -1);
      // Match nominal cap height using browser font metrics. Hershey glyphs
      // are not available in Canvas; this is intentionally an approximation.
      ctx.font = '100px "JetBrains Mono", Consolas, monospace';
      const cap = ctx.measureText("H").actualBoundingBoxAscent || 72;
      ctx.font = `${Math.max(0.01, capHeight * 100 / cap)}px "JetBrains Mono", Consolas, monospace`;
      ctx.textBaseline = "alphabetic";
      ctx.textAlign = ["center", "right"].includes(style.alignment) ? style.alignment : "left";
      const m = ctx.measureText(text);
      const left = Number.isFinite(m.actualBoundingBoxLeft) ? -m.actualBoundingBoxLeft :
        (ctx.textAlign === "center" ? -m.width / 2 : ctx.textAlign === "right" ? -m.width : 0);
      const right = Number.isFinite(m.actualBoundingBoxRight) ? m.actualBoundingBoxRight : left + m.width;
      const ascent = m.actualBoundingBoxAscent || capHeight;
      const descent = m.actualBoundingBoxDescent || capHeight * 0.2;
      if (style.background_color != null) {
        const pad = 4 / scale;
        ctx.fillStyle = rgb(style.background_color);
        ctx.fillRect(left - pad, -ascent - pad, right - left + 2 * pad, ascent + descent + 2 * pad);
      }
      ctx.fillStyle = ctx.strokeStyle = rgb(style.color);
      const weight = number(style.line_width_px, 1, 1, 64);
      if (weight > 1) {
        ctx.lineWidth = (weight - 1) / scale;
        ctx.lineJoin = "round";
        ctx.strokeText(text, 0, 0);
      }
      ctx.fillText(text, 0, 0);
    });
  }

  function arrow(ctx, points, style, scale) {
    if (!path(points)) return;
    const tip = points.at(-1);
    let dx = 0, dy = 0, len = 0;
    for (let i = points.length - 2; i >= 0; i--) {
      dx = tip[0] - points[i][0]; dy = tip[1] - points[i][1]; len = Math.hypot(dx, dy);
      if (len > 1e-8) break;
    }
    if (len <= 1e-8) return;
    const h = Math.min(number(style.head_length_mm, 15, 0.1, LIMIT.coord), len * 0.8);
    const a = rad(number(style.head_angle_deg, 25, 1, 89));
    dx /= len; dy /= len;
    const back = h * Math.cos(a), half = h * Math.sin(a);
    const x = tip[0] - dx * back, y = tip[1] - dy * back;
    stroke(ctx, points, style, scale);
    stroke(ctx, [[x - dy * half, y + dx * half], tip, [x + dy * half, y - dx * half]],
      { ...style, line_style: "solid" }, scale);
  }

  function drawObjects(ctx, objects, scale) {
    if (!Number.isFinite(scale) || scale <= 0) return;
    const sorted = list(objects).slice(0, LIMIT.objects).filter(o => o && typeof o === "object" && o.visible !== false)
      .sort((a, b) => number(a.z_index, 0) - number(b.z_index, 0));
    for (const o of sorted) {
      const s = o.style && typeof o.style === "object" ? o.style : {};
      switch (o.type) {
        case "line": case "polyline": stroke(ctx, o.points_mm, s, scale, !!o.closed); break;
        case "polygon": polygon(ctx, o, s, scale); break;
        case "point": marker(ctx, o.position_mm, s, scale); break;
        case "text": label(ctx, o.position_mm, o.text, s, scale); break;
        case "arrow": arrow(ctx, o.points_mm, s, scale); break;
      }
    }
  }

  function groups(raw) {
    if (!Array.isArray(raw) || !raw.length) return [];
    return point(raw[0]) ? [raw] : raw.filter(p => Array.isArray(p) && p.length && p.every(point));
  }

  // Matches the native rendering order up to (but excluding) the raster.
  function drawSensed(ctx, preview, scale) {
    const color = rgb(preview.timber_color, "#FFFFFF");
    for (const p of [...groups(preview.contour_mm), ...groups(preview.holes_mm)]) {
      if (p.length >= 3) stroke(ctx, p, { color, line_width_px: 2 }, scale, true);
    }
    const corners = groups(preview.corners_mm);
    corners.forEach((g, gi) => g.forEach((p, i) => {
      marker(ctx, p, { color, radius_px: 4, marker: "dot" }, scale);
      const name = corners.length === 1 ? `C${i + 1}` : `T${gi + 1}C${i + 1}`;
      label(ctx, [p[0] + 6 / scale, p[1] + 6 / scale], name, { color, font_scale: 0.35 }, scale);
    }));
    for (const defect of list(preview.defects)) {
      if (!defect || typeof defect !== "object") continue;
      const p = [defect.x_mm ?? defect.x, defect.y_mm ?? defect.y];
      marker(ctx, p, { color: "#FFA500", marker: "x", radius_px: 7, line_width_px: 2 }, scale);
    }
  }

  // After raster: handdraw, generic mosaic/design objects, then legacy channels.
  // The backend has already removed all legacy elements replaced by objects.
  function drawEffective(ctx, preview, scale) {
    drawObjects(ctx, preview.handdraw_objects, scale);
    // Selective overrides can promote large legacy drawings. Batch the
    // effective Design objects in global z-order, as in the Table view.
    const ordered = list(preview.projection_objects)
      .filter(o => o && typeof o === "object" && o.visible !== false)
      .sort((a, b) => number(a.z_index, 0) - number(b.z_index, 0));
    for (let start = 0; start < ordered.length; start += LIMIT.objects) {
      drawObjects(ctx, ordered.slice(start, start + LIMIT.objects), scale);
    }
    const mill = { color: rgb(preview.mill_color, "#00DCFF"), line_width_px: number(preview.mill_thickness_px, 2) };
    const cut = { color: rgb(preview.cut_color, "#FF3B30"), line_width_px: number(preview.cut_thickness_px, 3) };
    list(preview.mill_geo).forEach(p => stroke(ctx, p, mill, scale));
    list(preview.cut_geo).forEach(p => stroke(ctx, p, cut, scale));
    const color = rgb(preview.point_color, "#30D158");
    const radius = number(preview.drill_radius_px, 7, 1, 128);
    list(preview.points_geo).forEach(p => {
      marker(ctx, p, { color, radius_px: radius, marker: "circle", line_width_px: 2 }, scale);
      marker(ctx, p, { color, radius_px: radius, marker: "cross", line_width_px: 1 }, scale);
    });
    list(preview.labels).forEach(o => {
      if (o && typeof o === "object") label(ctx, o.pos || o.position_mm, o.text, {
        color: rgb(preview.label_color, "#FFD60A"), font_scale: number(preview.label_scale, 0.45),
        line_width_px: number(preview.label_thickness, 1), alignment: "left"
      }, scale);
    });
  }

  window.eWoodXProjectionRenderer = Object.freeze({ drawObjects, drawSensed, drawEffective });
})();
