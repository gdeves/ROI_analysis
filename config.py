"""
config.py — Configuration centralisée du projet ROI Scan
=========================================================

Tous les chemins, URLs et paramètres constants sont ici.
Facile à modifier : un seul endroit pour tout.
"""

import os

# ============================================================================
#  CHEMINS
# ============================================================================

# Chemin de base du projet
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))

# Dossiers
ROIS_DIRECTORY = os.path.join(PROJECT_ROOT, "rois")
LOG_DIRECTORY = os.path.join(PROJECT_ROOT, "log")


# Créer les dossiers s'ils n'existent pas
os.makedirs(ROIS_DIRECTORY, exist_ok=True)
os.makedirs(LOG_DIRECTORY, exist_ok=True)

# ============================================================================
#  CRIO — Connexion
# ============================================================================

CRIO_HOST = "aif-ifaisceau"
CRIO_PORT1 = 6300
CRIO_PORT2 = 6400

# ============================================================
#  CRIO — Calibration (steps / (µm·MeV))
# ============================================================
CRIO_CALIB_X = 11.0    # steps / (µm·MeV)
CRIO_CALIB_Y = 11.5
CRIO_ENERGY_MEV = 3.0  # énergie par défaut (MeV)
CRIO_TIMEOUT = 3.0  # secondes

# ============================================================
# Stage XYZ — EPICS
# ============================================================
STAGE_PREFIX = "AIF-NANO-XPS:"
STAGE_MOTOR_X = "m1"
STAGE_MOTOR_Y = "m3"
STAGE_MOTOR_Z = "m2"

# ============================================================================
#  VIDÉO
# ============================================================================

VIDEO_URL = "http://aif-video4/axis-cgi/jpg/image.cgi?camera=4"
VIDEO_CAPTURE_INTERVAL_MS = 100  # Intervalle entre captures (ms)
VIDEO_INIT_TIMEOUT_MS = 3000      # Timeout initialisation (ms)

# ============================================================================
#  IMAGE — Calibration
# ============================================================================
MAGNIFICATION_1 = "4x"
MAGNIFICATION_2 = '10x'
MAGNIFICATION_3 = '20x'
MAGNIFICATION_4 = "Other"
DEFAULT_MAGNIFICATION = '20x'
ACTUAL_MAGNIFICATION = "AIF-NANO-XPS:BA_selectObject"


# Taille réelle de la zone scannée (µm)
SCAN_SIZE_X_4X = 313.0 * 5    # Mode 4x
SCAN_SIZE_Y_4X = 262.0 * 5
SCAN_SIZE_X_20X = 313.0 * 2      # Mode 20x
SCAN_SIZE_Y_20X = 262.0 * 2
SCAN_SIZE_X_10X = 313.0 * 2       # Mode 10x
SCAN_SIZE_Y_10X = 262.0 *2

# Dimension image capteur (pixels)
SENSOR_WIDTH = 768
SENSOR_HEIGHT = 576

# Matrice d'étalonnage (transformation faisceau)
# À adapter selon votre calibration
CALIBRATION_MATRIX = {
    'a': 16.941356848294028,
    'b': 0.1758,
    'c': -0.22232221789966494,
    'd': 15.69726547,
    'e': -5579.544,
    'f': -3529.21239777
}

# ============================================================================
#  ROI MANAGER
# ============================================================================

# Taille max d'une grille avant découpe en sous-ROI
MAX_GRID_SIZE = 256
DEFAULT_ROI_WIDTH = 120         # Largeur de la roi (µm)
DEFAULT_ROI_HEIGHT = 120         # Largeur de la roi (µm)

# Valeurs par défaut
DEFAULT_STEP_UM = 0.5         # Pas du maillage (µm)
DEFAULT_DWELL_US = 300        # Temps de dwell (µs)
DEFAULT_TIME_PER_POINT_MS = 100  # Temps par point (ms)
DEFAULT_OVERLAP_UM = 10.0  # µm


# ============================================================================
#  INTERFACE
# ============================================================================

# Taille des poignées ROI (pixels)
ROI_HANDLE_SIZE = 12

# Taille fenêtre
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 800

# Fenêtre vidéo — ratio par rapport à l'image
VIDEO_WINDOW_SCALE = 1.6

# ============================================================================
#  THREADS
# ============================================================================

THREAD_CRIO_TIMEOUT = 0.5 #second
THREAD_REFRESH_TIME = 0.2 #second
THREAD_TIME_BETWEEN_SCAN = 10

# ============================================================================
#  LOGGING
# ============================================================================

LOG_LEVEL = "INFO"  # DEBUG, INFO, WARNING, ERROR
LOG_FORMAT = "[%(asctime)s] %(levelname)s — %(name)s : %(message)s"



# ============================================================================
#  COULEURS (optionnel — pour les prints stylisés)
# ============================================================================

class Colors:
    """Codes ANSI pour couleur terminale."""
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BLUE = '\033[94m'
    RESET = '\033[0m'
    BOLD = '\033[1m'
    line_color = (0, 255, 0)
    point_color = (255, 255, 0)
    red = (255, 0, 0)
    blue = (0, 0, 255)

# Messages stylisés
MSG_SUCCESS = f"{Colors.GREEN}✅{Colors.RESET}"
MSG_WARNING = f"{Colors.YELLOW}⚠{Colors.RESET}"
MSG_ERROR = f"{Colors.RED}❌{Colors.RESET}"
MSG_INFO = f"{Colors.BLUE}ℹ{Colors.RESET}"
