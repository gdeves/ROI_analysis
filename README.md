# ROI Scan — Application Modulaire

Architecture refactorisée avec **séparation complète des responsabilités**.

## 📁 Structure du Projet

```
roi_scan/
├── main.py                          # Point d'entrée
├── config.py                        # Configuration centralisée
│
├── managers/
│   ├── __init__.py
│   ├── instrument_manager.py        # Contrôle des appareils
│   ├── roi_manager.py               # Calculs ROI
│   ├── ui_manager.py                # Interface GUI
│   └── video_manager.py             # Capture vidéo
│
├── threads/
│   ├── __init__.py
│   └── scan_thread.py               # Boucle de scan auto
│
├── rois/                            # Fichiers ROI
│   └── example.txt

```

## 🚀 Installation

### 1. Créer la structure
```bash
mkdir roi_scan
cd roi_scan
mkdir managers threads rois logs
```

### 2. Copier les fichiers
Placer les fichiers Python dans les dossiers appropriés :
- `main.py`, `config.py` → racine
- `instrument_manager.py`, `roi_manager.py`, `ui_manager.py`, `video_manager.py` → `managers/`
- `__init__.py` → `managers/` (contenu du fichier `__init___managers.py`)
- `scan_thread.py` → `threads/`
- `__init__.py` → `threads/` (contenu du fichier `__init___threads.py`)

### 3. Dépendances Python
```bash
pip install pyqtgraph numpy opencv-python shapely
```

### 4. Configuration
Éditer `config.py` pour adapter :
- `CRIO_HOST`, `CRIO_PORT1`, `CRIO_PORT2`
- `VIDEO_URL`
- `ROIS_DIRECTORY`
- Etc.

## ▶️ Lancer l'app

```bash
python main.py
```

## 📚 Architecture

### **6 Modules Principaux**

#### 1. **InstrumentManager** (`managers/instrument_manager.py`)
Contrôle des appareils : CRIO, stage, capteur.

```python
instruments = InstrumentManager()
instruments.connect_all()
instruments.set_energy(3.0)
instruments.send_scan_data(points, ldx, ldy)
instruments.start_scan()
```

#### 2. **ROIManager** (`managers/roi_manager.py`)
Calculs ROI : maillage, point-in-polygon, découpe > 256×256.

```python
roi_mgr = ROIManager()
roi_mgr.set_step(1.0)
points = roi_mgr.get_points_in_roi(my_roi)
roi_mgr.save_roi(my_roi, "output.txt")
roi_mgr.import_roi_files(["file1.txt", "file2.txt"])
```

#### 3. **VideoManager** (`managers/video_manager.py`)
Capture vidéo asynchrone (thread).

```python
video = VideoManager(url="http://...")
video.frame_ready.connect(callback)  # Signal Qt
video.start()
video.pause()  # ou resume()
video.stop()
```

#### 4. **UIManager** (`managers/ui_manager.py`)
Interface GUI complète.

```python
ui = UIManager()
ui.refresh_roi_list(roi_data)
ui.set_status_message("Prêt")
ui.show_error("Erreur", "Message d'erreur")
```

#### 5. **ScanThread** (`threads/scan_thread.py`)
Boucle de scan automatique (Run All).

```python
scan = ScanThread(roi_list, instruments, dwtime, tpp, delay)
scan.log.connect(status_callback)      # Signal Qt
scan.finished.connect(finished_callback)
scan.start()
scan.skip()   # Passer au ROI suivant
scan.stop_all()  # Arrêter complètement
```

#### 6. **MainApp** (`main.py`)
Orchestration : câble tous les managers.

```python
app = MainApp()
app.run()  # Lance la boucle Qt
```

---

## 🔧 Configuration

Tous les paramètres centralisés dans `config.py` :

```python
# Instruments
CRIO_HOST = "aif-ifaisceau"
CRIO_PORT1 = 6300

# Vidéo
VIDEO_URL = "http://aif-video4/axis-cgi/jpg/image.cgi?camera=4"

# ROI
MAX_GRID_SIZE = 256
DEFAULT_STEP_UM = 1.0

# Interface
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 800
```

**Modifie un seul endroit pour changer les paramètres globaux.**

---

## 💡 Exemples d'utilisation

### Tester ROIManager indépendamment
```python
from managers.roi_manager import ROIManager

roi_mgr = ROIManager()
roi_mgr.set_step(1.0)

# Charger des fichiers
roi_mgr.import_roi_files(["roi1.txt", "roi2.txt"])

# Afficher le nombre de ROI
print(f"ROI importées : {roi_mgr.get_roi_count()}")

for roi_dict in roi_mgr.roi_data_list:
    print(f"  {roi_dict['name']} : {len(roi_dict['points'])} points")
```

### Tester InstrumentManager
```python
from managers.instrument_manager import InstrumentManager

inst = InstrumentManager()
inst.connect_all()
print(inst.get_status_string())
inst.set_energy(3.0)
x, y, z = inst.get_stage_position()
inst.disconnect()
```

### Utiliser VideoManager sans Qt
```python
from managers.video_manager import VideoManager

# Juste capture une frame
frame = VideoManager.capture_single_frame("http://...")
print(f"Frame capturée : {frame.shape}")
```

---

## 🎯 Ajouter une fonctionnalité

**Exemple : ajouter un bouton "Export JSON"**

1. **Dans `managers/ui_manager.py`** — ajouter le widget :
```python
def _create_toolbar(self):
    self.btExportJSON = QtWidgets.QPushButton("📄 Export JSON")
    grpCrio.addWidget(self.btExportJSON)  # dans le groupe CRIO
```

2. **Dans `main.py`** — connecter le signal :
```python
def _connect_signals(self):
    self.ui.btExportJSON.clicked.connect(self._on_export_json)

def _on_export_json(self):
    import json
    row = self.ui.roi_list.currentRow()
    if row >= 0:
        d = self.roi_manager.roi_data_list[row]
        with open("export.json", "w") as f:
            json.dump(d, f, indent=2)
        self.ui.set_status_message("✓ Exporté en JSON")
```

**Voilà !** Pas de pollution du code.

---

## 🔄 Flux de l'application

```
┌─────────────────────────────────────────────┐
│           MainApp.run()                     │
│     (lance la boucle Qt principale)         │
└──────────────┬──────────────────────────────┘
               │
    ┌──────────┴──────────┬──────────────────┐
    ▼                     ▼                   ▼
┌─────────┐         ┌────────┐         ┌──────────┐
│UIManager│         │ Managers│        │ Threads │
│         │         │         │        │          │
│ Affiche │◄────────┤ Logique │────────┤ AsyncIO │
│ widgets │ signaux │ métier  │commands│          │
└─────────┘         └────────┘        └──────────┘
    │                   │                   │
    └───────────────────┴───────────────────┘
              MainApp callbacks
```

**Flux d'un clic "Import ROI"** :
1. User clique → signal Qt
2. `UIManager` émet signal
3. `MainApp._on_import_roi()` appelé
4. Appelle `roi_manager.import_roi_files()`
5. `roi_manager` charge les fichiers
6. Retour à `MainApp`
7. Appelle `ui.refresh_roi_list()` pour afficher

**Clair, découplé, testable.**

---

## 🧪 Tests unitaires

Grâce à la séparation, on peut tester chaque manager indépendamment :

```python
# test_roi_manager.py
import unittest
from managers.roi_manager import ROIManager

class TestROIManager(unittest.TestCase):
    def setUp(self):
        self.mgr = ROIManager()
    
    def test_load_roi_file(self):
        d = self.mgr.load_roi_file("test_roi.txt")
        self.assertIsNotNone(d)
        self.assertIn('points', d)
    
    def test_make_aller_retour(self):
        points = [(0, 0), (1, 1), (2, 2)]
        ar = ROIManager.make_aller_retour(points)
        self.assertEqual(len(ar), 6)

if __name__ == '__main__':
    unittest.main()
```

---

## 📝 Logging

Activer le logging (optionnel) dans `config.py` :

```python
LOG_LEVEL = "DEBUG"  # Plus détaillé
LOG_FILE = os.path.join(LOGS_DIRECTORY, "roi_scan.log")
```

---

## 🐛 Dépannage

### "ModuleNotFoundError: No module named 'CRionScanner'"
Vérifier le chemin dans `config.py` :
```python
sys.path.append("D:\\scripts_python\\classes_instruments")
```

### Vidéo ne se charge pas
Vérifier l'URL dans `config.py` :
```python
VIDEO_URL = "http://aif-video4/axis-cgi/jpg/image.cgi?camera=4"
```

### Stage ne répond pas
Vérifier que `XYZStage()` est bien importée et initialisée dans `InstrumentManager`.

---

## 📖 Documentation supplémentaire

- Voir `GUIDE_ARCHITECTURE.md` pour détails complets
- Chaque classe a des docstrings détaillées (help(...))
- Configuration centralisée dans `config.py`

---

## 📄 Licence

Utilisez librement selon vos besoins.

---

**ROI Scan — Modulaire, maintenable, testable** 🚀
