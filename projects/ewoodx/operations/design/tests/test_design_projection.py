"""Automated tests for eWoodX Design-to-Projection & Mosaic Middleware."""

from __future__ import annotations

import base64
import io
import json
import unittest

import ezdxf
import numpy as np
import pymupdf as fitz
from PIL import Image, ImageDraw

from projects.ewoodx.operations.design.design_parsers import (
    parse_design_file,
    vectorize_raster_contours,
)
from projects.ewoodx.operations.design.ewoodx_bridge import (
    build_ewoodx_projector_payload,
    extract_board_summary,
    normalize_input_board_json,
)
from projects.ewoodx.operations.design.mosaic_engine import (
    DesignTransform,
    MosaicConfig,
    MosaicEngine,
    clip_polyline_to_polygons,
    clip_polyline_to_rect,
    effective_scale,
    point_in_polygon,
    scaled_design_to_workspace,
    workspace_to_scaled_design,
)
from projects.ewoodx.operations.design.sample_scenarios import (
    generate_sample_blueprint_pdf,
    generate_sample_fitting_dxf,
    generate_sample_mosaic_dxf,
    generate_sample_sketch_png,
    get_builtin_board_scenarios,
)
from projects.ewoodx.operations.design_composer import (
    EWoodXDesignComposer as DesignProjectorSession,
    MosaicUpdateRequest,
    PartToggleRequest,
    RescanBoardRequest,
    TransformUpdateRequest,
    ProjectionWidthRequest,
    ProjectorDisplayRequest,
    LayerVisibilityRequest,
    VectorizeRequest,
)
from projects.ewoodx.operations.design.projection_styles import (
    normalize_projection_style,
    resolve_stroke_style,
    resolve_text_style,
    transform_source_style,
)
from projects.ewoodx.operations.projection.projection_objects import (
    ProjectionObjectRenderer,
)
from projects.ewoodx.operations.projection.projector_geometry import (
    ProjectorGeometry,
)
from projects.ewoodx.operations.projection.projector_renderer import (
    ProjectorRenderer,
)


class TestDesignProjectionMiddleware(unittest.TestCase):

    def test_dxf_import_1to1_and_scale_lock(self) -> None:
        raw = generate_sample_fitting_dxf()
        design = parse_design_file(raw, "panel_960x620.dxf")

        self.assertEqual(design.file_format, "dxf")
        self.assertTrue(design.scale_locked)
        self.assertFalse(design.needs_scale_prompt)
        self.assertAlmostEqual(design.base_width_mm, 960.0, delta=1.0)
        self.assertAlmostEqual(design.base_height_mm, 620.0, delta=1.0)
        self.assertGreater(len(design.polylines), 5)
        self.assertGreater(len(design.points), 0)

        # Verify scale cannot be altered in session for DXF
        session = DesignProjectorSession()
        session.load_design_bytes(raw, "panel_960x620.dxf")
        snap = session.update_transform(TransformUpdateRequest(scale=3.5))
        self.assertAlmostEqual(snap["mosaic"]["effective_scale"], 1.0, places=5)
        self.assertAlmostEqual(snap["mosaic"]["scaled_width_mm"], 960.0, delta=1.0)

    def test_pdf_import_vectors_and_user_scaling(self) -> None:
        raw = generate_sample_blueprint_pdf()
        design = parse_design_file(raw, "plano_1a5.pdf")

        self.assertEqual(design.file_format, "pdf")
        self.assertFalse(design.scale_locked)
        self.assertTrue(design.needs_scale_prompt)
        self.assertTrue(design.has_raster)
        self.assertAlmostEqual(design.base_width_mm, 297.0, delta=1.0)
        self.assertAlmostEqual(design.base_height_mm, 210.0, delta=1.0)
        self.assertGreater(len(design.polylines), 0)

        session = DesignProjectorSession()
        session.load_design_bytes(raw, "plano_1a5.pdf")
        snap = session.update_transform(TransformUpdateRequest(scale=5.0, confirm_scale=True))
        self.assertAlmostEqual(snap["mosaic"]["effective_scale"], 5.0, places=3)
        self.assertAlmostEqual(snap["mosaic"]["scaled_width_mm"], 297.0 * 5.0, delta=3.0)
        self.assertFalse(snap["design"]["needs_scale_prompt"])

    def test_image_import_scaling_and_vectorization(self) -> None:
        img = Image.new("RGB", (400, 200), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.rectangle([40, 30, 360, 170], outline=(0, 0, 0), width=6)
        draw.ellipse([150, 50, 250, 150], outline=(0, 0, 0), width=6)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        raw = buf.getvalue()

        design = parse_design_file(raw, "sketch.png")
        self.assertEqual(design.file_format, "image")
        self.assertFalse(design.scale_locked)
        self.assertTrue(design.needs_scale_prompt)
        self.assertTrue(design.has_raster)

        polys = vectorize_raster_contours(
            design.raster_png_bytes,
            design.base_width_mm,
            design.base_height_mm,
        )
        self.assertGreater(len(polys), 0)

        session = DesignProjectorSession()
        session.load_design_bytes(raw, "sketch.png")
        snap = session.update_transform(TransformUpdateRequest(target_width_mm=1000.0))
        self.assertAlmostEqual(snap["mosaic"]["scaled_width_mm"], 1000.0, delta=1.0)
        self.assertAlmostEqual(snap["mosaic"]["scaled_height_mm"], 500.0, delta=1.0)

    def test_board_json_formats(self) -> None:
        # Simplified meters JSON
        simple = normalize_input_board_json({"width_m": 1.10, "height_m": 0.80, "thickness_mm": 25.0})
        summary = extract_board_summary(simple)
        self.assertAlmostEqual(summary["length_mm"], 1100.0, delta=0.5)
        self.assertAlmostEqual(summary["width_mm"], 800.0, delta=0.5)
        self.assertAlmostEqual(summary["thickness_mm"], 25.0, delta=0.1)

        # Native multi-timber JSON
        scenarios = get_builtin_board_scenarios()
        multi = normalize_input_board_json(scenarios["multi_timber_pair"]["measurement"])
        multi_sum = extract_board_summary(multi)
        self.assertEqual(len(multi_sum["contours_mm"]), 2)

    def test_lock_to_board_prevents_drag_and_follows_board(self) -> None:
        session = DesignProjectorSession(start_with_test_scenario="fit_dxf")
        s1 = session.update_transform(TransformUpdateRequest(offset_x_mm=350.0, offset_y_mm=180.0))
        self.assertAlmostEqual(s1["transform"]["offset_x_mm"], 350.0, delta=0.1)

        # Lock to board
        s2 = session.update_transform(TransformUpdateRequest(locked_to_board=True))
        self.assertTrue(s2["transform"]["locked_to_board"])

        # Attempt to drag -> must stay locked
        s3 = session.update_transform(TransformUpdateRequest(offset_x_mm=700.0, offset_y_mm=500.0))
        self.assertAlmostEqual(s3["transform"]["offset_x_mm"], 350.0, delta=0.1)
        self.assertAlmostEqual(s3["transform"]["offset_y_mm"], 180.0, delta=0.1)

    def test_liang_barsky_clipping(self) -> None:
        poly = [[-50.0, 50.0], [150.0, 50.0]]
        clipped = clip_polyline_to_rect(poly, 0.0, 0.0, 100.0, 100.0)
        self.assertEqual(len(clipped), 1)
        self.assertAlmostEqual(clipped[0][0][0], 0.0, places=3)
        self.assertAlmostEqual(clipped[0][1][0], 100.0, places=3)

    def test_mosaic_2x2_tiling_and_shared_seam_fiducials(self) -> None:
        session = DesignProjectorSession(start_with_test_scenario="mosaic_2x2")
        s_tile0 = session.get_state_snapshot()
        self.assertEqual(s_tile0["mosaic_config"]["mode"], "mosaic")
        tiles = s_tile0["mosaic"]["tiles"]
        self.assertEqual(len(tiles), 4)  # 2x2 grid for 2200x1300 on 1200x800 with 50mm overlap

        # Check all projected cut coordinates lie cleanly within the projection window
        pw = s_tile0["mosaic"]["projection_window"]
        for poly in s_tile0["mosaic"]["projection_geometry"]["cut_geo"]:
            for pt in poly:
                self.assertGreaterEqual(pt[0], pw["x0"] - 0.1)
                self.assertLessEqual(pt[0], pw["x1"] + 0.1)
                self.assertGreaterEqual(pt[1], pw["y0"] - 0.1)
                self.assertLessEqual(pt[1], pw["y1"] + 0.1)

        # Verify Tile 0 (F1C1) right seam and Tile 1 (F1C2) left seam share IDENTICAL world coordinates & labels!
        labels_t0 = {lb["text"] for lb in s_tile0["mosaic"]["projection_geometry"]["labels"]}
        self.assertIn("V1-F1A", labels_t0)
        self.assertIn("V1-F1B", labels_t0)

        shift0_x = s_tile0["mosaic"]["projection_geometry"]["shift_x_mm"]
        shift0_y = s_tile0["mosaic"]["projection_geometry"]["shift_y_mm"]
        seam0 = s_tile0["mosaic"]["projection_geometry"]["seam_lines"][0]
        world_seam0_x = seam0[0][0] - shift0_x

        s_tile1 = session.update_mosaic(MosaicUpdateRequest(active_tile_index=1))
        labels_t1 = {lb["text"] for lb in s_tile1["mosaic"]["projection_geometry"]["labels"]}
        self.assertIn("V1-F1A", labels_t1)
        self.assertIn("V1-F1B", labels_t1)

        shift1_x = s_tile1["mosaic"]["projection_geometry"]["shift_x_mm"]
        seam1 = s_tile1["mosaic"]["projection_geometry"]["seam_lines"][0]
        world_seam1_x = seam1[0][0] - shift1_x
        self.assertAlmostEqual(world_seam0_x, world_seam1_x, delta=0.05)

    def test_compatibility_with_native_ewoodx_projector_renderer(self) -> None:
        session = DesignProjectorSession(start_with_test_scenario="mosaic_2x2")
        payload = session.get_ewoodx_payload()

        # Render with Prottay's actual ProjectorRenderer using identity-like scale homography
        H = np.array([
            [0.65, 0.0, 40.0],
            [0.0, 0.65, 40.0],
            [0.0, 0.0, 1.0],
        ], dtype=np.float32)
        geom = ProjectorGeometry(
            homography=H,
            projector_height_mm=2300.0,
            projector_pos_x_mm=920.0,
            projector_pos_y_mm=50.0,
        )
        renderer = ProjectorRenderer(geometry=geom)
        frame = renderer.render(
            data=payload,
            is_connected=True,
            packet_count=1,
            thickness_mm=payload["thickness_mm"],
        )
        self.assertEqual(frame.ndim, 3)
        self.assertEqual(frame.shape[2], 3)
        self.assertGreater(int(np.count_nonzero(frame)), 5000)

    def test_polygon_clipping_rotated_board(self) -> None:
        scenarios = get_builtin_board_scenarios()
        angled = scenarios["board_1100x800_angled"]["measurement"]
        poly = angled["contour_mm"]
        # Long horizontal line cutting across the entire table through the rotated board
        line = [[0.0, 520.0], [1780.0, 520.0]]
        clipped = clip_polyline_to_polygons(line, [poly])
        self.assertEqual(len(clipped), 1)
        # Endpoints must lie on/inside the rotated polygon (strictly narrower than full 1780mm table)
        seg = clipped[0]
        self.assertGreater(seg[0][0], 200.0)
        self.assertLess(seg[-1][0], 1580.0)
        mid_x = 0.5 * (seg[0][0] + seg[-1][0])
        mid_y = 0.5 * (seg[0][1] + seg[-1][1])
        self.assertTrue(point_in_polygon(mid_x, mid_y, poly))

    def test_progressive_heterogeneous_nesting_flow(self) -> None:
        # Starts with Board #1 (1200x800) stamped DONE + Board #2 (1100x800 5.5 deg) auto-nested!
        session = DesignProjectorSession(start_with_test_scenario="progressive_demo")
        s1 = session.get_state_snapshot()
        self.assertEqual(s1["mosaic_config"]["mode"], "progressive")
        prog1 = s1["mosaic"]["progressive"]
        self.assertEqual(prog1["completed_count"], 1)
        self.assertEqual(prog1["active_board_number"], 2)
        cov1 = prog1["coverage_pct"]
        self.assertGreater(cov1, 25.0)
        self.assertEqual(len(prog1["completed_regions_world"]), 1)
        # Active board #2 (1100x800 rotated 5.5 deg) must auto-square to 5.5 deg
        self.assertAlmostEqual(s1["transform"]["rotation_deg"], 5.5, delta=0.5)
        # Must emit exact straight overlap joint cut line against Board #1 AND trim polygon!
        jcuts2 = prog1["joint_cut_lines"]
        self.assertEqual(len(jcuts2), 1)
        self.assertAlmostEqual(jcuts2[0]["length_mm"], 800.0, delta=5.0)
        self.assertEqual(len(prog1["overlap_trim_polygons"]), 1)
        self.assertGreater(prog1["material_stats"]["utilization_pct"], 85.0)
        # Native eWoodX projector payload must also carry the joint cut line!
        payload2 = session.get_ewoodx_payload()
        self.assertEqual(len(payload2["joint_cut_geo"]), 1)
        # Projected geometry must include polygon clip boundaries
        self.assertIsNotNone(s1["mosaic"]["projection_geometry"]["clip_polygons_mm"])

        # Commit Board #2 (1100x800 rotated 5.5 deg) -> coverage jumps cleanly
        s2 = session.step_next()
        prog2 = s2["mosaic"]["progressive"]
        self.assertEqual(prog2["completed_count"], 2)
        self.assertGreater(prog2["coverage_pct"], cov1 + 20.0)

        # Scan Board #3 of a COMPLETELY DIFFERENT shape (1600x560 long plank) -> auto-nests squarely!
        s3 = session.load_board_scenario("board_1600x560_plank")
        self.assertAlmostEqual(s3["board"]["length_mm"], 1600.0, delta=2.0)
        self.assertAlmostEqual(s3["board"]["width_mm"], 560.0, delta=2.0)
        # Board #3 must merge collinear horizontal saw cut across #1 and #2 into ONE 1600mm cut!
        jcuts3 = s3["mosaic"]["progressive"]["joint_cut_lines"]
        self.assertEqual(len(jcuts3), 1)
        self.assertAlmostEqual(jcuts3[0]["length_mm"], 1600.0, delta=5.0)
        s3_done = session.step_next()
        prog3 = s3_done["mosaic"]["progressive"]
        self.assertEqual(prog3["completed_count"], 3)
        self.assertGreater(prog3["coverage_pct"], prog2["coverage_pct"] + 15.0)

        # Scan Board #4 (920x660 -3.5 deg) -> auto-squares to -3.5 deg, produces 2 orthogonal L-cuts -> 100%!
        s4 = session.load_board_scenario("board_920x660_scrap")
        jcuts4 = s4["mosaic"]["progressive"]["joint_cut_lines"]
        self.assertEqual(len(jcuts4), 2)
        s4_done = session.step_next()
        self.assertGreaterEqual(s4_done["mosaic"]["progressive"]["coverage_pct"], 99.0)

        # Back reviews completed Board #4 then Board #3; Next steps forward cleanly
        s_rev4 = session.step_back()
        self.assertEqual(s_rev4["mosaic"]["progressive"]["reviewing_index"], 4)
        s_rev3 = session.step_back()
        self.assertEqual(s_rev3["mosaic"]["progressive"]["reviewing_index"], 3)
        s_fwd4 = session.step_next()
        self.assertEqual(s_fwd4["mosaic"]["progressive"]["reviewing_index"], 4)
        s_live = session.step_next()
        self.assertIsNone(s_live["mosaic"]["progressive"]["reviewing_index"])

        # Undo drops the last stamped region cleanly
        s_undo = session.undo_last_region()
        self.assertEqual(s_undo["mosaic"]["progressive"]["completed_count"], 3)

    def test_sample_sketch_png_and_pdf_1to1_option(self) -> None:
        raw_png = generate_sample_sketch_png()
        session = DesignProjectorSession()
        s_img = session.load_design_bytes(raw_png, "ejemplo_plantilla_imagen.png")
        self.assertEqual(s_img["design"]["file_format"], "image")
        self.assertFalse(s_img["design"]["scale_locked"])
        self.assertTrue(s_img["design"]["needs_scale_prompt"])
        # User scales image by specifying real physical height in mm
        s_img_scaled = session.update_transform(TransformUpdateRequest(target_height_mm=650.0))
        self.assertAlmostEqual(s_img_scaled["mosaic"]["scaled_height_mm"], 650.0, delta=1.5)
        self.assertFalse(s_img_scaled["design"]["needs_scale_prompt"])

        # PDF can be kept at 1:1 real scale OR scaled freely
        raw_pdf = generate_sample_blueprint_pdf()
        s_pdf = session.load_design_bytes(raw_pdf, "plano.pdf")
        self.assertEqual(s_pdf["design"]["file_format"], "pdf")
        s_pdf_1to1 = session.update_transform(TransformUpdateRequest(scale=1.0, confirm_scale=True))
        self.assertAlmostEqual(s_pdf_1to1["mosaic"]["effective_scale"], 1.0, places=4)
        self.assertFalse(s_pdf_1to1["design"]["needs_scale_prompt"])

    def test_assembly_parts_bounding_box_list_and_csv(self) -> None:
        session = DesignProjectorSession()
        snap = session.load_sample_design("assembly_frame_dxf")
        parts = snap["mosaic"]["parts"]

        # Assembly DXF has 10 polylines: 2x 1600x90, 2x 760x65 (+/-38 deg), 4x 720x80, 2x 400x70
        self.assertEqual(parts["total_count"], 10)
        self.assertEqual(parts["group_count"], 4)
        self.assertAlmostEqual(parts["master_bbox"]["width_mm"], 1600.0, delta=1.5)
        self.assertAlmostEqual(parts["master_bbox"]["height_mm"], 900.0, delta=1.5)

        # Verify diagonal braces (+/-38 deg) get EXACT squared OBB (620 x 65 mm) despite tilted AABB!
        tilted = [it for it in parts["items"] if not it["is_orthogonal"]]
        self.assertEqual(len(tilted), 2)
        for br in tilted:
            self.assertAlmostEqual(br["length_mm"], 620.0, delta=1.5)
            self.assertAlmostEqual(br["width_mm"], 65.0, delta=1.5)
            self.assertAlmostEqual(abs(br["angle_deg"]), 38.0, delta=1.0)
            # Axis-aligned AABB must be significantly larger than OBB width because it's rotated!
            self.assertGreater(br["aabb_h_mm"], 400.0)

        # Toggle prepared checklist & verify CSV export
        s_chk = session.toggle_part_prepared(PartToggleRequest(part_id="P01", prepared=True))
        self.assertEqual(s_chk["mosaic"]["parts"]["prepared_count"], 1)
        csv_text = session.build_parts_csv().decode("utf-8-sig")
        self.assertIn("Largo_OBB_mm", csv_text)
        self.assertIn("P01,", csv_text)
        self.assertIn(",SI", csv_text)

    def test_rescan_accidentally_moved_board_preserves_exact_local_coords(self) -> None:
        session = DesignProjectorSession(start_with_test_scenario="progressive_demo")
        before = session.get_state_snapshot()
        s = effective_scale(session.design, session.transform)
        sw = session.design.base_width_mm * s
        sh = session.design.base_height_mm * s

        # Record design-local coordinates of ALL 4 physical corners of Board #2 BEFORE bump
        corners_before = before["board"]["contours_mm"][0]
        design_corners_before = [
            workspace_to_scaled_design(pt[0], pt[1], sw, sh, session.transform)
            for pt in corners_before
        ]
        jcut_len_before = before["mosaic"]["progressive"]["joint_cut_lines"][0]["length_mm"]
        util_before = before["mosaic"]["progressive"]["material_stats"]["utilization_pct"]

        # Accidentally bump AND rotate the board on the workbench!
        res = session.rescan_moved_board(
            RescanBoardRequest(dx_mm=95.0, dy_mm=-45.0, d_angle_deg=6.5, auto_project=True)
        )
        after = res["state"]
        self.assertTrue(res["rescanned"])
        self.assertTrue(res["rescan"]["size_match"])
        self.assertAlmostEqual(res["rescan"]["dx_mm"], 95.0, delta=0.5)
        self.assertAlmostEqual(res["rescan"]["dy_mm"], -45.0, delta=0.5)
        self.assertAlmostEqual(res["rescan"]["d_angle_deg"], 6.5, delta=0.2)
        self.assertFalse(after["projector_display"]["blanked"])

        # Every single physical board corner must map back to the EXACT same design mm (< 0.25 mm error!)
        corners_after = after["board"]["contours_mm"][0]
        design_corners_after = [
            workspace_to_scaled_design(pt[0], pt[1], sw, sh, session.transform)
            for pt in corners_after
        ]
        for p_before, p_after in zip(design_corners_before, design_corners_after):
            err = float(np.hypot(p_after[0] - p_before[0], p_after[1] - p_before[1]))
            self.assertLess(err, 0.25)

        # Joint cut line length and material utilization must remain identical after bump recovery!
        jcut_len_after = after["mosaic"]["progressive"]["joint_cut_lines"][0]["length_mm"]
        util_after = after["mosaic"]["progressive"]["material_stats"]["utilization_pct"]
        self.assertAlmostEqual(jcut_len_after, jcut_len_before, delta=1.0)
        self.assertAlmostEqual(util_after, util_before, delta=0.5)


class TestDesignCoordinateConvention(unittest.TestCase):

    def test_dxf_preserves_y_up_geometry_and_text_rotation(self) -> None:
        doc = ezdxf.new("R2010")
        doc.header["$INSUNITS"] = 4
        model = doc.modelspace()
        model.add_lwpolyline([(-20, -30), (80, -30), (80, 10), (-5, 50)])
        model.add_text(
            "UP",
            dxfattribs={
                "insert": (0, 0),
                "height": 5,
                "rotation": 30,
            },
        )
        buf = io.StringIO()
        doc.write(buf)

        design = parse_design_file(buf.getvalue().encode("utf-8"), "asymmetric.dxf")
        np.testing.assert_allclose(
            design.polylines[0]["points"],
            [[0, 0], [100, 0], [100, 40], [15, 80]],
            atol=0.01,
        )
        self.assertAlmostEqual(design.labels[0]["source_style"]["rotation_deg"], 30.0)

    def test_pdf_vectors_and_text_follow_displayed_page_rotation(self) -> None:
        unit = 25.4 / 72.0

        for rotation in (0, 90, 180, 270):
            with self.subTest(rotation=rotation):
                with fitz.open() as doc:
                    page = doc.new_page(width=200, height=100)
                    page.draw_line((20, 15), (90, 45), color=(1, 0, 0))
                    page.insert_text((25, 30), "UP")
                    page.set_rotation(rotation)
                    raw = doc.tobytes()

                design = parse_design_file(raw, "asymmetric.pdf")
                if rotation == 0:
                    expected = [[20, 85], [90, 55]]
                elif rotation == 90:
                    expected = [[85, 180], [55, 110]]
                elif rotation == 180:
                    expected = [[180, 15], [110, 45]]
                else:
                    expected = [[15, 20], [45, 90]]

                np.testing.assert_allclose(
                    design.polylines[0]["points"],
                    np.array(expected) * unit,
                    atol=0.01,
                )
                record = design.metadata["source_text_records"][0]
                self.assertAlmostEqual(
                    record["source_style"]["rotation_deg"],
                    (-rotation) % 360.0,
                    places=5,
                )

                # The original raster is not flipped during parsing.
                raster = Image.open(io.BytesIO(design.raster_png_bytes))
                self.assertAlmostEqual(
                    raster.width / raster.height,
                    design.base_width_mm / design.base_height_mm,
                    delta=0.02,
                )

    def test_vectorized_image_uses_bottom_left_origin(self) -> None:
        img = Image.new("RGB", (100, 80), color="white")
        ImageDraw.Draw(img).rectangle((10, 5, 30, 20), fill="black")
        buf = io.BytesIO()
        img.save(buf, format="PNG")

        lines = vectorize_raster_contours(buf.getvalue(), 100.0, 80.0)
        self.assertEqual(len(lines), 1)
        points = lines[0]["points"]
        self.assertAlmostEqual(min(p[1] for p in points), 60.0, delta=0.1)
        self.assertAlmostEqual(max(p[1] for p in points), 75.0, delta=0.1)

    def test_world_transform_rotation_and_inverse(self) -> None:
        tr = DesignTransform(rotation_deg=90.0)
        position = scaled_design_to_workspace(100, 30, 100, 60, tr)
        np.testing.assert_allclose(position, [50, 80], atol=0.001)

        for flip_x in (False, True):
            for flip_y in (False, True):
                tr = DesignTransform(
                    offset_x_mm=15.0,
                    offset_y_mm=32.0,
                    rotation_deg=37.0,
                    flip_x=flip_x,
                    flip_y=flip_y,
                )
                position = scaled_design_to_workspace(10, 40, 100, 60, tr)
                original = workspace_to_scaled_design(*position, 100, 60, tr)
                np.testing.assert_allclose(original, [10, 40], atol=0.002)

    def test_mosaic_top_row_and_vertical_neighbor_registration(self) -> None:
        session = DesignProjectorSession(start_with_test_scenario="mosaic_2x2")
        first = session.get_state_snapshot()
        tiles = first["mosaic"]["tiles"]
        self.assertEqual(first["coordinate_system"], "y_up")
        self.assertGreater(tiles[0]["y0"], tiles[2]["y0"])
        self.assertTrue(tiles[0]["has_bottom"])
        self.assertTrue(tiles[2]["has_top"])

        lower = session.update_mosaic(MosaicUpdateRequest(active_tile_index=2))

        def label_world(state, name):
            proj = state["mosaic"]["projection_geometry"]
            label = next(lb for lb in proj["labels"] if lb["text"] == name)
            return [
                label["pos"][0] - proj["shift_x_mm"],
                label["pos"][1] - proj["shift_y_mm"],
            ]

        for name in ("H1-C1A", "H1-C1B"):
            np.testing.assert_allclose(
                label_world(first, name),
                label_world(lower, name),
                atol=0.05,
            )

    def test_rotated_top_left_alignment(self) -> None:
        session = DesignProjectorSession(start_with_test_scenario="fit_dxf")
        session.update_transform(TransformUpdateRequest(rotation_deg=30.0))
        state = session.update_transform(TransformUpdateRequest(action="align_top_left"))
        design_bounds = state["mosaic"]["design_bounds"]
        board_bounds = state["board"]["bounds"]
        margin = state["mosaic_config"]["margin_mm"]
        self.assertAlmostEqual(design_bounds["min_x"], board_bounds["min_x"] + margin, delta=0.05)
        self.assertAlmostEqual(design_bounds["max_y"], board_bounds["max_y"] - margin, delta=0.05)

    @staticmethod
    def _y_up_projector() -> ProjectorRenderer:
        # Synthetic calibrated view: positive world Y maps upward in pixels.
        geometry = ProjectorGeometry(
            homography=np.array([
                [1.0, 0.0, 0.0],
                [0.0, -1.0, 100.0],
                [0.0, 0.0, 1.0],
            ], dtype=np.float32),
            projector_height_mm=2000.0,
            projector_pos_x_mm=50.0,
            projector_pos_y_mm=50.0,
        )
        return ProjectorRenderer(geometry=geometry)

    def test_physical_raster_orientation_and_legacy_compatibility(self) -> None:
        renderer = self._y_up_projector()
        img = Image.new("RGBA", (20, 20), (0, 0, 255, 255))
        ImageDraw.Draw(img).rectangle((0, 0, 19, 9), fill=(255, 0, 0, 255))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        raster = {
            "encoding": "png_base64",
            "png_base64": base64.b64encode(buf.getvalue()).decode("ascii"),
            "opacity": 1.0,
            "transform": {
                "coordinate_system": "y_up",
                "center_x_mm": 50.0,
                "center_y_mm": 50.0,
                "width_mm": 40.0,
                "height_mm": 40.0,
            },
        }
        canvas = np.zeros((101, 101, 3), dtype=np.uint8)
        renderer._render_projection_raster(canvas, raster, 0.0)
        np.testing.assert_array_equal(canvas[35, 40], [0, 0, 255])
        np.testing.assert_array_equal(canvas[65, 40], [255, 0, 0])

        raster["transform"]["rotation_deg"] = 90.0
        canvas[:] = 0
        renderer._render_projection_raster(canvas, raster, 0.0)
        np.testing.assert_array_equal(canvas[50, 35], [0, 0, 255])
        np.testing.assert_array_equal(canvas[50, 65], [255, 0, 0])

        raster["transform"]["rotation_deg"] = 0.0
        raster["transform"]["flip_y"] = True
        canvas[:] = 0
        renderer._render_projection_raster(canvas, raster, 0.0)
        np.testing.assert_array_equal(canvas[35, 40], [255, 0, 0])

        # An older external producer must keep the original mapping.
        raster["transform"].pop("coordinate_system")
        raster["transform"]["flip_y"] = False
        canvas[:] = 0
        renderer._render_projection_raster(canvas, raster, 0.0)
        np.testing.assert_array_equal(canvas[35, 40], [255, 0, 0])

    def test_source_text_orientation_and_reflection_parity(self) -> None:
        renderer = ProjectionObjectRenderer(geometry=self._y_up_projector().geometry)
        settings = normalize_projection_style({"text_size_mode": "source"})

        for flip_x in (False, True):
            for flip_y in (False, True):
                source_style = transform_source_style(
                    {"text_height_mm": 8.0, "rotation_deg": 0.0},
                    rotation_deg=90.0,
                    flip_x=flip_x,
                    flip_y=flip_y,
                )
                style = resolve_text_style(
                    {"role": "reference", "source_style": source_style},
                    settings,
                    {},
                )
                command = renderer._prepare_text({"position_mm": [50, 50], "text": "F"}, style)
                corners = command["physical_text"]["world_corners"]
                right = corners[1] - corners[0]
                down = corners[3] - corners[0]
                self.assertGreater(right[1] * (-1 if flip_x else 1), 0.0)
                self.assertGreater(down[0] * (-1 if flip_y else 1), 0.0)
                self.assertEqual(style["mirrored"], flip_x ^ flip_y)

        legacy = renderer._prepare_text(
            {"position_mm": [50, 50], "text": "F"},
            {"text_height_mm": 8.0, "rotation_deg": 0.0},
        )
        corners = legacy["physical_text"]["world_corners"]
        self.assertGreater(corners[3][1], corners[0][1])


class TestSelectiveProjectionWidths(unittest.TestCase):

    @staticmethod
    def _set_width(session, scope, value, target=None):
        return session.update_projection_width(ProjectionWidthRequest(
            design_id=session.design.design_id if session.design else None,
            scope=scope,
            target=target,
            width_px=value,
        ))

    @staticmethod
    def _table(state):
        return {o["id"]: o for o in state["table_preview"]["projection_objects"]}

    @staticmethod
    def _projected(state, source_id):
        return [o for o in state["projection_preview"]["projection_objects"]
                if o.get("source_id") == source_id]

    def test_global_layer_object_inheritance_and_reset(self) -> None:
        session = DesignProjectorSession(start_with_test_scenario="fit_dxf")
        original = session.get_state_snapshot()
        original_table = self._table(original)
        polyline = next(o for o in original_table.values() if o["type"] == "polyline")
        target, layer = polyline["id"], polyline["layer"]
        state = self._set_width(session, "global", 7)
        state = self._set_width(session, "layer", 11, layer)
        state = self._set_width(session, "object", 4, target)
        for item in self._table(state).values():
            expected = 4 if item["id"] == target else 11 if item["layer"] == layer else 7
            self.assertEqual(item["style"]["line_width_px"], expected)
            self.assertNotIn("line_width_mm", item["style"])
            for projected in self._projected(state, item["id"]):
                self.assertEqual(projected["style"]["line_width_px"], expected)
        self.assertEqual(state["mosaic"]["world_design"], original["mosaic"]["world_design"])
        self.assertEqual(state["transform"], original["transform"])
        self.assertFalse(state["can_undo_design"])
        state = self._set_width(session, "object", None, target)
        self.assertEqual(self._table(state)[target]["style"]["line_width_px"], 11)
        state = self._set_width(session, "layer", None, layer)
        self.assertEqual(self._table(state)[target]["style"]["line_width_px"], 7)
        state = self._set_width(session, "global", None)
        self.assertEqual(self._table(state), original_table)
        self.assertEqual(state["projection_preview"], original["projection_preview"])

    def test_source_width_override_preserves_source_pattern_and_metadata(self) -> None:
        record = {
            "id": "E1_F0001", "source_id": "E1", "role": "reference", "layer": "A",
            "source_style": {"line_width_mm": 2.5, "line_style": "dashed", "dash_pattern_mm": [4.0, 2.0]},
        }
        source = json.loads(json.dumps(record))
        settings = normalize_projection_style({"line_width_mode": "source", "line_pattern_mode": "source"})
        original = resolve_stroke_style(record, settings, {})
        self.assertEqual(original["line_width_mm"], 2.5)
        settings = normalize_projection_style({**settings, "width_overrides": {
            "global": 9, "layers": {"A": 7}, "objects": {"E1": 5},
        }})
        style = resolve_stroke_style(record, settings, {})
        self.assertEqual(style["line_width_px"], 5)
        self.assertNotIn("line_width_mm", style)
        self.assertEqual(style["line_style"], original["line_style"])
        self.assertEqual(record, source)

    def test_point_and_text_have_unique_ids_and_independent_widths(self) -> None:
        session = DesignProjectorSession(start_with_test_scenario="fit_dxf")
        state = session.update_projector_display(ProjectorDisplayRequest(
            projection_style={"text_size_mode": "source"},
        ))
        targets = state["projection_style_targets"]
        self.assertEqual(len(targets), len({o["id"] for o in targets}))
        point = next(o for o in targets if o["type"] == "point")
        text = next(o for o in targets if o["type"] == "text")
        original = self._table(state)
        state = self._set_width(session, "object", 12, point["id"])
        state = self._set_width(session, "object", 8, text["id"])
        table = self._table(state)
        self.assertEqual(table[point["id"]]["style"]["line_width_px"], 12)
        self.assertEqual(table[point["id"]]["style"]["marker"], "circle_cross")
        self.assertEqual(table[point["id"]]["style"]["radius_px"], original[point["id"]]["style"]["radius_px"])
        self.assertEqual(table[text["id"]]["style"]["line_width_px"], 8)
        self.assertEqual(table[text["id"]]["style"]["text_height_mm"], original[text["id"]]["style"]["text_height_mm"])
        for item in (point, text):
            projected = self._projected(state, item["id"])
            self.assertTrue(projected)
            self.assertEqual(projected[0]["style"], table[item["id"]]["style"])
        self.assertEqual(state["projection_style_targets"], targets)

    def test_mosaic_fragments_share_source_override(self) -> None:
        session = DesignProjectorSession(start_with_test_scenario="mosaic_2x2")
        state = session.get_state_snapshot()
        by_source = {}
        for index in range(len(state["mosaic"]["tiles"])):
            tile = session.update_mosaic(MosaicUpdateRequest(active_tile_index=index))
            for record in tile["mosaic"]["projection_geometry"]["styled_geometry"]:
                if record["type"] == "polyline":
                    by_source.setdefault(record["source_id"], set()).add(index)
        target, indices = next((key, value) for key, value in by_source.items() if len(value) > 1)
        self._set_width(session, "object", 13, target)
        for index in indices:
            state = session.update_mosaic(MosaicUpdateRequest(active_tile_index=index))
            fragments = self._projected(state, target)
            self.assertTrue(fragments)
            self.assertTrue(all(o["style"]["line_width_px"] == 13 for o in fragments))
            self.assertEqual(self._table(state)[target]["style"]["line_width_px"], 13)

    def test_hidden_layer_and_design_lifecycle(self) -> None:
        session = DesignProjectorSession(start_with_test_scenario="fit_dxf")
        state = session.get_state_snapshot()
        target = next(o for o in state["projection_style_targets"] if o["type"] == "polyline")
        self._set_width(session, "global", 6)
        session.update_layer_visibility(LayerVisibilityRequest(visibility={target["layer"]: False}))
        state = self._set_width(session, "object", 14, target["id"])
        self.assertNotIn(target["id"], self._table(state))
        self.assertFalse(self._projected(state, target["id"]))
        self.assertIn(target, state["projection_style_targets"])
        state = session.update_layer_visibility(LayerVisibilityRequest(visibility={target["layer"]: True}))
        self.assertEqual(self._table(state)[target["id"]]["style"]["line_width_px"], 14)
        old_id = session.design.design_id
        state = session.load_design_bytes(generate_sample_fitting_dxf(), "new.dxf")
        self.assertEqual(state["projection_width_overrides"], {"global": 6, "layers": {}, "objects": {}})
        with self.assertRaises(ValueError):
            session.update_projection_width(ProjectionWidthRequest(
                design_id=old_id, scope="object", target=target["id"], width_px=10,
            ))
        with self.assertRaises(ValueError):
            self._set_width(session, "layer", 5, "missing-layer")
        with self.assertRaises(ValueError):
            self._set_width(session, "object", 5, "missing-object")
        with self.assertRaises(ValueError):
            self._set_width(session, "unsupported", 5)
        with self.assertRaises(ValueError):
            self._set_width(session, "global", 65)

    def test_style_is_available_after_board_commit(self) -> None:
        session = DesignProjectorSession(start_with_test_scenario="progressive_demo")
        before = session.get_state_snapshot()
        self.assertFalse(before["can_edit_design"])
        target = before["projection_style_targets"][0]["id"]
        after = self._set_width(session, "object", 16, target)
        self.assertEqual(after["mosaic"]["progressive"], before["mosaic"]["progressive"])
        self.assertEqual(after["transform"], before["transform"])
        self.assertFalse(after["can_edit_design"])
        self.assertFalse(after["can_undo_design"])
        self.assertEqual(self._table(after)[target]["style"]["line_width_px"], 16)

    def test_revectorization_does_not_recycle_object_override(self) -> None:
        session = DesignProjectorSession()
        session.load_design_bytes(generate_sample_sketch_png(), "sample.png")
        state = session.vectorize_current_raster(VectorizeRequest())
        targets = state["projection_style_targets"]
        self.assertTrue(targets)
        old_ids = {o["id"] for o in targets}
        self._set_width(session, "layer", 7, "Vectorized_Contours")
        self._set_width(session, "object", 19, targets[0]["id"])
        state = session.vectorize_current_raster(VectorizeRequest())
        self.assertTrue(state["projection_style_targets"])
        self.assertTrue(old_ids.isdisjoint({o["id"] for o in state["projection_style_targets"]}))
        self.assertEqual(state["projection_width_overrides"]["objects"], {})
        self.assertEqual(state["projection_width_overrides"]["layers"], {"Vectorized_Contours": 7})

    def test_native_source_text_and_marker_width(self) -> None:
        geom = ProjectorGeometry(np.array([[1., 0., 0.], [0., -1., 256.], [0., 0., 1.]]), 2300., 0., 0.)
        renderer = ProjectionObjectRenderer(geometry=geom)
        text = {"type": "text", "position_mm": [50, 100], "text": "F", "style": {
            "color": "#FFFFFF", "coordinate_system": "y_up", "text_height_mm": 32,
            "line_width_px": 1, "stroke_override_px": 1,
        }}
        point = {"type": "point", "position_mm": [160, 100], "style": {
            "color": "#FFFFFF", "radius_px": 12, "marker": "circle_cross", "line_width_px": 1,
        }}
        thin = np.zeros((256, 256, 3), dtype=np.uint8)
        renderer.render(thin, [text, point])
        wide = np.zeros_like(thin)
        text["style"].update(line_width_px=9, stroke_override_px=9)
        point["style"]["line_width_px"] = 9
        renderer.render(wide, [text, point])
        self.assertGreater(np.count_nonzero(thin), 0)
        self.assertGreater(np.count_nonzero(wide[:, :120]), np.count_nonzero(thin[:, :120]))
        self.assertGreater(np.count_nonzero(wide[:, 120:]), np.count_nonzero(thin[:, 120:]))

    def test_native_large_design_payload_batches_preserve_geometry(self) -> None:
        geom = ProjectorGeometry(np.array([[1., 0., 0.], [0., -1., 200.], [0., 0., 1.]]), 2300., 0., 0.)
        renderer = ProjectorRenderer(geometry=geom)
        renderer.show_hud = False
        renderer.object_renderer.MAX_OBJECTS = 2
        payload = {"source": "ewoodx_design_projector", "projection_objects": [
            {"type": "polyline", "points_mm": [[100, y], [200, y]],
             "style": {"line_width_px": 5, "color": "#FFFFFF"}}
            for y in (40, 80, 120)
        ]}
        frame = renderer.render(payload)
        for y in (40, 80, 120):
            self.assertTrue(np.all(frame[200-y, 150] > 0))


if __name__ == "__main__":
    unittest.main()
