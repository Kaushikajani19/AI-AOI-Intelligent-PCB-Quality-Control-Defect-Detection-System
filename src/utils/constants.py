# PCB AOI System-wide constants (V3)

APP_VERSION = "3.1.1"

# Legacy statuses (preserved for backward compatibility)
STATUS_PASS = "PASS"
STATUS_FAIL = "FAIL"

# Official Inspection Decision Statuses
STATUS_READY = "READY"
STATUS_REVIEW_REQUIRED = "REVIEW REQUIRED"
STATUS_ERROR = "ERROR"
STATUS_INCOMPLETE = "INCOMPLETE"
STATUS_DETECTION_ONLY = "DETECTION ONLY"
STATUS_NOT_RUN = "NOT_RUN"

ALL_INSPECTION_STATUSES = [
    STATUS_READY,
    STATUS_PASS,
    STATUS_FAIL,
    STATUS_REVIEW_REQUIRED,
    STATUS_ERROR,
    STATUS_INCOMPLETE,
    STATUS_DETECTION_ONLY,
]

# Inspection Modes
MODE_COMPONENT_ONLY = "component_only"
MODE_CIRCUIT_ONLY = "circuit_only"
MODE_COMBINED = "combined"

INSPECTION_MODE_LABELS = {
    MODE_COMPONENT_ONLY: "Component Inspection Only",
    MODE_CIRCUIT_ONLY: "Circuit Defect Inspection Only",
    MODE_COMBINED: "Combined Inspection",
}

# State Machine workflow statuses
STATE_IDLE = "IDLE"
STATE_PROCESSING = "PROCESSING"
STATE_COMPLETED = "COMPLETED"
STATE_ERROR = "ERROR"

# Overlay Colors
COLOR_PASS = "#16A34A"
COLOR_FAIL = "#DC2626"
COLOR_WARNING = "#D97706"
COLOR_INFO = "#2563EB"
COLOR_CRACK = "#2563EB"

# V3 Semantic UI Status Colors
STATUS_COLORS = {
    STATUS_PASS: {"bg": "#ECFDF5", "fg": "#15803D", "border": "#86EFAC"},
    STATUS_FAIL: {"bg": "#FEF2F2", "fg": "#B91C1C", "border": "#FCA5A5"},
    STATUS_REVIEW_REQUIRED: {"bg": "#FFFBEB", "fg": "#B45309", "border": "#FCD34D"},
    STATUS_ERROR: {"bg": "#FDF2F8", "fg": "#BE185D", "border": "#F9A8D4"},
    STATUS_INCOMPLETE: {"bg": "#F1F5F9", "fg": "#334155", "border": "#CBD5E1"},
    STATUS_DETECTION_ONLY: {"bg": "#EFF6FF", "fg": "#1D4ED8", "border": "#93C5FD"},
    STATUS_READY: {"bg": "#F8FAFC", "fg": "#475569", "border": "#E2E8F0"},
    STATUS_NOT_RUN: {"bg": "#F8FAFC", "fg": "#64748B", "border": "#E2E8F0"},
}

# Legacy Component Categories
COMPONENT_TYPES = ["IC", "Resistor", "Capacitor", "LED", "Diode", "Connector"]

# Default inspection criteria bounds
MIN_CONFIDENCE = 0.0
MAX_CONFIDENCE = 1.0
MIN_IOU = 0.0
MAX_IOU = 1.0
DEFAULT_CONFIDENCE = 0.25
DEFAULT_IOU = 0.45

VERIFICATION_POLICY = "V3.1 minimum quantities"
LEGACY_POLICY = "Legacy - policy unrecorded"
