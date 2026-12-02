from projects.ewoodx.config.workspace import (
    EWOODX_PROJECT_ROOT,
)


# ---------------------------------------------------------------------
# eWoodX sensing paths
# ---------------------------------------------------------------------

CALIBRATION_ROOT = (
    EWOODX_PROJECT_ROOT
    / "calibration_data"
)

# ---------------------------------------------------------------------
# eWoodX physical workspace
# ---------------------------------------------------------------------

TABLE_WIDTH_MM = (
    1798.0
)

TABLE_HEIGHT_MM = (
    1097.0
)

# ---------------------------------------------------------------------
# Arducam acquisition
# ---------------------------------------------------------------------

ARDUCAM_CAMERA_INDEX = 1

ARDUCAM_IMAGE_WIDTH = 1280
ARDUCAM_IMAGE_HEIGHT = 720


# ---------------------------------------------------------------------
# Arducam intrinsic calibration
# ---------------------------------------------------------------------

ARDUCAM_CHECKERBOARD_INNER_CORNERS = (
    13,
    8,
)

ARDUCAM_CHECKERBOARD_SQUARE_SIZE_MM = (
    20.0
)


# ---------------------------------------------------------------------
# Arducam calibration directory layout
# ---------------------------------------------------------------------

ARDUCAM_CALIBRATION_LAYOUT = {
    "intrinsic": (
        "arducam/intrinsic"
    ),
    "intrinsic_images": (
        "arducam/intrinsic/images"
    ),
    "extrinsic": (
        "arducam/extrinsic"
    ),
    "extrinsic_images": (
        "arducam/extrinsic/images"
    ),
}

# ---------------------------------------------------------------------
# Arducam extrinsic calibration
# ---------------------------------------------------------------------

ARDUCAM_ARUCO_DICTIONARY = (
    "DICT_4X4_50"
)

ARDUCAM_MARKER_SIZE_MM = (
    150.0
)

ARDUCAM_MARKER_WORLD_POSITIONS_MM = {
    1: (0.0, 0.0),
    0: (TABLE_WIDTH_MM, 0.0),
    2: (0.0, TABLE_HEIGHT_MM),
    3: (
        TABLE_WIDTH_MM,
        TABLE_HEIGHT_MM,
    ),
}

ARDUCAM_MARKER_OUTER_CORNERS = {
    0: 0,
    1: 1,
    2: 2,
    3: 3,
}


# ---------------------------------------------------------------------
# Angetube acquisition
# ---------------------------------------------------------------------

ANGETUBE_CAMERA_INDEX = 1

ANGETUBE_IMAGE_WIDTH = 3840
ANGETUBE_IMAGE_HEIGHT = 2160

ANGETUBE_CAMERA_FPS = 30

ANGETUBE_CAMERA_FOURCC = (
    "MJPG"
)


# ---------------------------------------------------------------------
# Angetube camera control
# ---------------------------------------------------------------------

ANGETUBE_FOCUS_MODE = (
    "manual"
)

ANGETUBE_FOCUS_VALUE = (
    390
)

ANGETUBE_EXPOSURE_MODE = (
    "auto"
)

ANGETUBE_EXPOSURE_VALUE = (
    -5
)

ANGETUBE_BRIGHTNESS = (
    62
)

ANGETUBE_CONTRAST = (
    64
)

ANGETUBE_SATURATION = (
    32
)

ANGETUBE_SHARPNESS = (
    32
)

ANGETUBE_GAIN = (
    0
)

ANGETUBE_BACKLIGHT_COMPENSATION = (
    0
)

ANGETUBE_WHITE_BALANCE_MODE = (
    "auto"
)

ANGETUBE_WHITE_BALANCE_TEMPERATURE = (
    5000
)

ANGETUBE_DIGITAL_ZOOM = (
    1.50
)


# ---------------------------------------------------------------------
# Angetube intrinsic calibration
# ---------------------------------------------------------------------

ANGETUBE_CHECKERBOARD_INNER_CORNERS = (
    5,
    8,
)

ANGETUBE_CHECKERBOARD_SQUARE_SIZE_MM = (
    20.0
)

ANGETUBE_CALIBRATION_MODEL = (
    "fisheye"
)

ANGETUBE_FISHEYE_BALANCE = (
    0.0
)

ANGETUBE_FISHEYE_FOV_SCALE = (
    1.0
)

ANGETUBE_FISHEYE_CHECK_COND = (
    True
)

ANGETUBE_FISHEYE_RECOMPUTE_EXTRINSIC = (
    True
)

ANGETUBE_FISHEYE_FIX_SKEW = (
    True
)


# ---------------------------------------------------------------------
# Angetube calibration directory layout
# ---------------------------------------------------------------------

ANGETUBE_CALIBRATION_LAYOUT = {
    "intrinsic": (
        "webcam_angetube/intrinsic"
    ),
    "intrinsic_images": (
        "webcam_angetube/intrinsic/images"
    ),
    "extrinsic": (
        "webcam_angetube/extrinsic"
    ),
    "extrinsic_images": (
        "webcam_angetube/extrinsic/images"
    ),
}


# ---------------------------------------------------------------------
# Angetube extrinsic calibration
# ---------------------------------------------------------------------

ANGETUBE_ARUCO_DICTIONARY = (
    "DICT_4X4_50"
)

ANGETUBE_MARKER_SIZE_MM = (
    150.0
)

ANGETUBE_MARKER_WORLD_POSITIONS_MM = {
    1: (0.0, 0.0),
    0: (TABLE_WIDTH_MM, 0.0),
    2: (0.0, TABLE_HEIGHT_MM),
    3: (
        TABLE_WIDTH_MM,
        TABLE_HEIGHT_MM,
    ),
}

ANGETUBE_MARKER_OUTER_CORNERS = {
    0: 0,
    1: 1,
    2: 2,
    3: 3,
}

# ---------------------------------------------------------------------
# eWoodX timber segmentation
# ---------------------------------------------------------------------

TIMBER_MIN_CONTOUR_AREA_PX = (
    5000
)

TIMBER_CONTOUR_APPROX_FACTOR = (
    0.004
)

TIMBER_THICKNESS_MM = (
    0.0
)

# ---------------------------------------------------------------------
# Multi-timber segmentation
# ---------------------------------------------------------------------

MULTI_TIMBER_MIN_CONTOUR_AREA_PX = 3000

MULTI_TIMBER_MIN_HOLE_AREA_PX = 500


# ---------------------------------------------------------------------
# Thickness reference plate detection
# ---------------------------------------------------------------------

THICKNESS_PLATE_DIAMETER_MM = 100.0
THICKNESS_PLATE_MIN_CIRCULARITY = 0.65
THICKNESS_PLATE_DIAMETER_TOLERANCE = 0.35

THICKNESS_PLATES = {
    "red": {
        "thickness_mm": 10.0,
        "hsv_ranges": [
            {"lower": (0, 120, 35), "upper": (15, 255, 255)},
            {"lower": (165, 120, 35), "upper": (180, 255, 255)},
        ],
        "display_color_bgr": (0, 0, 255),
    },
    "blue": {
        "thickness_mm": 20.0,
        "hsv_ranges": [
            {"lower": (95, 100, 35), "upper": (135, 255, 255)},
        ],
        "display_color_bgr": (255, 100, 0),
    },
    "green": {
        "thickness_mm": 30.0,
        "hsv_ranges": [
            {"lower": (35, 70, 35), "upper": (85, 255, 255)},
        ],
        "display_color_bgr": (0, 200, 0),
    },
    "yellow": {
        "thickness_mm": 40.0,
        "hsv_ranges": [
            {"lower": (20, 100, 50), "upper": (35, 255, 255)},
        ],
        "display_color_bgr": (0, 255, 255),
    },
}


# ---------------------------------------------------------------------
# Hand-drawn shape detection
# ---------------------------------------------------------------------

HANDDRAW_MODEL_PATH = (
    EWOODX_PROJECT_ROOT
    / "operations"
    / "vision"
    / "detection"
    / "models"
    / "handdraw"
    / "best.pt"
)

HANDDRAW_DEVICE = "cpu"
HANDDRAW_CONFIDENCE = 0.15
HANDDRAW_IMAGE_SIZE = 640
HANDDRAW_IOU = 0.45


# ---------------------------------------------------------------------
# Arducam measurement setup
# ---------------------------------------------------------------------

ARDUCAM_CAMERA_HEIGHT_MM = (
    1750.0
)

# ---------------------------------------------------------------------
# Angetube measurement setup
# ---------------------------------------------------------------------

ANGETUBE_CAMERA_HEIGHT_MM = (
    2268.0
)