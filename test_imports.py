"""
test_imports_FIXED.py — Test avec la nouvelle structure locale

À placer dans roi_analysis_v2/ (racine du projet)

Utilisation :
    python test_imports_FIXED.py
"""

import sys
import os

print("=" * 70)
print("TEST DES IMPORTS — ROI Scan (Structure locale)")
print("=" * 70)

# ============================================================================
#  TEST 1 : Vérifier la structure des dossiers
# ============================================================================

print("\n[1/5] Test : Structure des dossiers")
print("-" * 70)

required_dirs = {
    'instruments': os.path.isdir('instruments'),
    'managers': os.path.isdir('managers'),
    'threads': os.path.isdir('threads'),
}

for folder, exists in required_dirs.items():
    if exists:
        print(f"✓ Dossier {folder}/ trouvé")
    else:
        print(f"❌ Dossier {folder}/ manquant")

required_files = {
    'instruments/xyz.py': os.path.isfile('instruments/xyz.py'),
    'instruments/crionscanner.py': os.path.isfile('instruments/crionscanner.py'),
    'instruments/__init__.py': os.path.isfile('instruments/__init__.py'),
    'managers/acquisition.py': os.path.isfile('managers/acquisition.py'),
}

for file, exists in required_files.items():
    if exists:
        print(f"✓ Fichier {file} trouvé")
    else:
        print(f"❌ Fichier {file} manquant")
        print(f"   → Vérifiez que vous avez copié/créé ce fichier")

# ============================================================================
#  TEST 2 : Importer XYZStage
# ============================================================================

print("\n[2/5] Test : Import XYZStage")
print("-" * 70)

try:
    from instruments.XYZ import XYZStage
    print("✓ XYZStage importé depuis instruments/xyz.py")
except ImportError as e:
    print(f"❌ Erreur import XYZStage : {e}")
    sys.exit(1)

# ============================================================================
#  TEST 3 : Importer CRionScanner
# ============================================================================

print("\n[3/5] Test : Import CRionScanner")
print("-" * 70)

try:
    from instruments.CRionScanner import CRionScanner
    print("✓ CRionScanner importé depuis instruments/crionscanner.py")
except ImportError as e:
    print(f"❌ Erreur import CRionScanner : {e}")
    sys.exit(1)

# ============================================================================
#  TEST 4 : Importer Acquisition
# ============================================================================

print("\n[4/5] Test : Import Acquisition")
print("-" * 70)

try:
    from managers.acquisition import Acquisition
    print("✓ Acquisition importé depuis managers/acquisition.py")
except ImportError as e:
    print(f"❌ Erreur import Acquisition : {e}")
    sys.exit(1)

# ============================================================================
#  TEST 5 : Importer InstrumentManager
# ============================================================================

print("\n[5/5] Test : Import InstrumentManager")
print("-" * 70)

try:
    from managers.instrument_manager import InstrumentManager
    print("✓ InstrumentManager importé")
except ImportError as e:
    print(f"❌ Erreur import InstrumentManager : {e}")
    print(f"   Details : {e}")
    sys.exit(1)

# ============================================================================
#  RÉSULTATS FINAUX
# ============================================================================

print("\n" + "=" * 70)
print("✅ TOUS LES IMPORTS FONCTIONNENT !")
print("=" * 70)

print("\nVous pouvez lancer l'application avec :")
print("    python main.py")

print("\n" + "=" * 70)