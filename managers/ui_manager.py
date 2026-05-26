"""
managers/ui_manager.py

Gère toute l'interface graphique — widgets, panneaux, dialogues.
"""

import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets
import numpy as np
import config
import epics as epix


class UIManager:
    """
    Gère toute l'interface graphique.
    
    Crée et organise :
        - La fenêtre principale
        - Le plot (image + ROI)
        - Les panneaux (toolbar, liste ROI)
        - Les widgets de contrôle
    
    Responsabilité unique : interface utilisateur.
    """
    
    def __init__(self):
        """Initialise et crée l'interface."""
        pg.mkQApp()
        
        self.main_win = QtWidgets.QMainWindow()
        self.main_win.setWindowTitle('ROI Scan')
        
        # Graphique principal
        self.win = pg.GraphicsLayoutWidget()
        self.main_win.setCentralWidget(self.win)
        
        # Crée les éléments
        self._create_plot()
        self._create_roi_items()
        self._create_toolbar()
        self._create_roi_list_dock()
        self._create_statusbar()
        
        self.main_win.show()
    
    # ========================================================================
    #  PLOT (IMAGE + ROI)
    # ========================================================================
    
    def _create_plot(self):
        """Crée le plot avec l'image et le maillage."""
        self.p1 = self.win.addPlot(title="", row=0, col=0, colspan=1)
        self.p1.showGrid(x=True, y=True)
        self.p1.setAspectLocked(True, ratio=1)
        
        # Image du serveur vidéo
        self.img = pg.ImageItem()
        self.p1.addItem(self.img)
        self.img.mouseClickEvent=lambda event: self.on_image_click(event) if hasattr(self, 'on_image_click') else None
       
        # Histogram LUT pour contraste
        self.hist = pg.HistogramLUTItem()
        self.hist.setImageItem(self.img)
        self.win.addItem(self.hist)
        self.hist.vb.setMouseEnabled(y=False)
        
    def update_image_transform(self, sizex, sizey):
        tr = QtGui.QTransform()
        tr.translate(-sizex / 2, -sizey / 2)
        tr.scale(sizex / config.SENSOR_WIDTH, sizey / config.SENSOR_HEIGHT)
        self.img.setTransform(tr)
    
    def _create_roi_items(self):
        """Crée les ROI (rect et libre) et les éléments de visualisation."""
        # ROI rectangulaire (par défaut)
        self.roi = pg.RectROI([-config.DEFAULT_ROI_WIDTH/2, -config.DEFAULT_ROI_HEIGHT/2], [config.DEFAULT_ROI_WIDTH, config.DEFAULT_ROI_HEIGHT])
        self.roi.addScaleHandle([0.5, 1], [0.5, 0.5])
        self.roi.addScaleHandle([0, 0.5], [0.5, 0.5])
        self.roi.addRotateHandle([0, 0], [0.5, 0.5])
        self.p1.addItem(self.roi)
        self.roi.setZValue(10)
        self.roi_angle = 0.0
        
        # Agrandir les handles pour meilleure visibilité
        self._set_handle_size(self.roi, config.ROI_HANDLE_SIZE)
        
        # ROI libre (polygone)
        self.roi_free = None
        self.draw_points = []
        self.draw_preview = pg.PlotCurveItem(pen=pg.mkPen('c', width=2))
        self.draw_scatter = pg.ScatterPlotItem(symbol='o', size=8,
                                                pen=pg.mkPen('c'),
                                                brush=pg.mkBrush('c'))
        self.p1.addItem(self.draw_preview)
        self.p1.addItem(self.draw_scatter)
        self.draw_preview.hide()
        self.draw_scatter.hide()
        
        # ROI active courante
        self.active_roi = self.roi
        
        # Scatter pour visualiser points importés
        self.scatter_import = pg.ScatterPlotItem(symbol='o', size=3,
                                                   pen=pg.mkPen(None),
                                                   brush=pg.mkBrush(255, 255, 0, 180))
        self.scatter_import.setZValue(8)
        self.p1.addItem(self.scatter_import)
        self.scatter_import.hide()
    
    @staticmethod
    def _set_handle_size(roi_item, size):
        """Agrandit les poignées d'une ROI."""
        for h in roi_item.getHandles():
            h.radius = size
            h.prepareGeometryChange()
            h.update()
    
    # ========================================================================
    #  TOOLBAR (BARRE DE CONTRÔLE)
    # ========================================================================
    
    def _create_toolbar(self):
        """Crée la barre d'outils avec les boutons et spinbox."""
        toolbar_widget = QtWidgets.QWidget()
        toolbar_layout = QtWidgets.QHBoxLayout(toolbar_widget)
        toolbar_layout.setContentsMargins(4, 2, 4, 2)
        toolbar_layout.setSpacing(8)
        
        # ── Groupe Vidéo ────────────────────────────────────
        self.btVideo = QtWidgets.QPushButton("⏸ Live")
        self.btVideo.setCheckable(True)
        self.btVideo.setChecked(True)
        
        self.lblBeam = QtWidgets.QLabel("Energy (MeV):")
        self.sbBeam = QtWidgets.QDoubleSpinBox(
            value=3.0, minimum=0.1, maximum=3.5,
            singleStep=0.1, decimals=3
        )
        
        self.cbObjectif = QtWidgets.QComboBox()
        self.cbObjectif.addItem(config.MAGNIFICATION_1) 
        self.cbObjectif.addItem(config.MAGNIFICATION_2) 
        self.cbObjectif.addItem(config.MAGNIFICATION_3)
        self.cbObjectif.addItem(config.MAGNIFICATION_4)
        # Initialiser la ComboBox pour sélectionner la troisième valeur (indice 2)
        obj_index=epix.caget(config.ACTUAL_MAGNIFICATION)
        # map caget index → combo index
        mapping = {0: 2,   # 0 → 20X
                1: 0,   # 1 → 4X
                2: 1,   # 2 → 10X
                3: 3}   # 3 → 40X ou autre

        combo_index = mapping.get(obj_index, 0)  # défaut = 0
        self.cbObjectif.setCurrentIndex(combo_index)
          

        grpVideo = self._make_group("Vidéo", [
            self.btVideo, self.lblBeam, self.sbBeam, self.cbObjectif
        ])
        
        # ── Groupe ROIs ─────────────────────────────────────
        self.lblStep = QtWidgets.QLabel("step (µm):")
        self.sbStep = QtWidgets.QDoubleSpinBox(value=0.5)
        
        self.btRoiMode = QtWidgets.QPushButton("ROI: Rect")
        self.btRoiMode.setCheckable(True)
        
        self.btReset = QtWidgets.QPushButton("Reset ROI")
        self.btReset.setEnabled(True)

        #Define ROI size
        self.cbRoiSize = QtWidgets.QCheckBox("Define ROI size")
        self.cbRoiSize.setChecked(False)
        self.lblroix = QtWidgets.QLabel("Roi Width (µm):")
        self.sbroix = QtWidgets.QDoubleSpinBox(value=100)
        self.sbroix.setRange(1,3000)
        self.sbroix.setSingleStep(1)
        self.sbroix.setDecimals(0) 
        self.lblroiy = QtWidgets.QLabel("Roi height (µm):")
        self.sbroiy = QtWidgets.QDoubleSpinBox(value=100)
        self.sbroiy.setRange(1,3000)
        self.sbroiy.setSingleStep(1)
        self.sbroiy.setDecimals(0)
        self.lblroiangle = QtWidgets.QLabel("Roi Angle (°):")
        self.sbroiangle = QtWidgets.QDoubleSpinBox(value=0.0)
        self.sbroiangle.setRange(0,360)
        self.sbroiangle.setSingleStep(0.1)
        self.sbroiangle.setDecimals(1)

        grpRoi = self._make_group("ROIs", [
            self.lblStep, self.sbStep, self.btRoiMode, self.btReset,self.cbRoiSize,self.lblroix,self.sbroix,self.lblroiy,self.sbroiy,self.lblroiangle,self.sbroiangle
        ])
        
        
        # Assemblage
        toolbar_layout.addWidget(grpVideo)
        toolbar_layout.addWidget(grpRoi)
  
        toolbar_layout.addStretch()
        
        proxy_toolbar = QtWidgets.QGraphicsProxyWidget()
        proxy_toolbar.setWidget(toolbar_widget)
        self.win.addItem(proxy_toolbar, row=1, col=0, colspan=1)
    
    @staticmethod
    def _make_group(title, widgets):
        """Helper : crée un QGroupBox avec widgets."""
        grp = QtWidgets.QGroupBox(title)
        lay = QtWidgets.QHBoxLayout(grp)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)
        for w in widgets:
            lay.addWidget(w)
        return grp
    
    # ========================================================================
    #  DOCK LISTE ROI (PANNEAU DROIT)
    # ========================================================================
    
    def _create_roi_list_dock(self):
        """Crée le panneau dock avec la liste ROI et les boutons."""
        dock_roi = QtWidgets.QDockWidget("Liste ROI", self.main_win)
        dock_roi.setMinimumWidth(260)
        dock_roi.setFeatures(
            QtWidgets.QDockWidget.DockWidgetFeature.NoDockWidgetFeatures
        )
        
        panel = QtWidgets.QWidget()
        panel_layout = QtWidgets.QVBoxLayout(panel)
        
        # Liste ROI
        self.roi_list = QtWidgets.QListWidget()
        self.roi_list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.MultiSelection)
        self.roi_list.setToolTip("Ctrl+Click pour sélectionner plusieurs")
        self.roi_list.itemSelectionChanged.connect(self.on_roi_selected)
        panel_layout.addWidget(self.roi_list)
        
        # Boutons import/send/visu/delete
        self.btGetRoi =  QtWidgets.QPushButton("📤 Get ROI")
        self.btImport = QtWidgets.QPushButton("📂 Importer ROI")
        self.btVisuList = QtWidgets.QPushButton("👁 Visualiser")
        self.btHideVisu = QtWidgets.QPushButton("🙈 Masquer")
        self.btDelList = QtWidgets.QPushButton("🗑 Supprimer")
        self.btClearList = QtWidgets.QPushButton("🗑 Clear List")
               
        for b in [self.btGetRoi,self.btImport, self.btVisuList,self.btHideVisu, self.btDelList,self.btClearList,]:
            panel_layout.addWidget(b)
        
        # Spinbox Dwell
        dwtime_layout = QtWidgets.QHBoxLayout()
        lblDwtime = QtWidgets.QLabel("dwell (µs):")
        self.sbDwtime = QtWidgets.QSpinBox()
        self.sbDwtime.setRange(1, 100000)
        self.sbDwtime.setValue(config.DEFAULT_DWELL_US)
        self.sbDwtime.setSuffix(" µs")
        dwtime_layout.addWidget(lblDwtime)
        dwtime_layout.addWidget(self.sbDwtime)
        panel_layout.addLayout(dwtime_layout)
        
        # Spinbox Temps/point
        tpp_layout = QtWidgets.QHBoxLayout()
        lblTpp = QtWidgets.QLabel("t/point (ms):")
        self.sbTpp = QtWidgets.QDoubleSpinBox()
        self.sbTpp.setRange(0.01, 100000)
        self.sbTpp.setValue(config.DEFAULT_TIME_PER_POINT_MS)
        self.sbTpp.setSuffix(" ms")
        tpp_layout.addWidget(lblTpp)
        tpp_layout.addWidget(self.sbTpp)
        panel_layout.addLayout(tpp_layout)
        
        
        # Overlap
        overlap_layout = QtWidgets.QHBoxLayout()
        lblOverlap = QtWidgets.QLabel("Overlap (µm):")
        self.sbOverlap = QtWidgets.QDoubleSpinBox()
        self.sbOverlap.setRange(0.0, 1000.0)
        self.sbOverlap.setValue(config.DEFAULT_OVERLAP_UM)
        self.sbOverlap.setSuffix(" µm")
        self.sbOverlap.setDecimals(1)
        overlap_layout.addWidget(lblOverlap)
        overlap_layout.addWidget(self.sbOverlap)
        panel_layout.addLayout(overlap_layout)
        
        # Boutons Run/Stop/Next
        self.btSendList = QtWidgets.QPushButton("➡️ Send ROI to CRIO")
        self.btRunSelected = QtWidgets.QPushButton("▶️ Run Selected ROIs")
        self.btRunAll = QtWidgets.QPushButton("🔁 Run All ROIs")
        self.btStopAll = QtWidgets.QPushButton("⏹️ Stop Acquisition")
        self.btNext = QtWidgets.QPushButton("⏭ Next ROI")
        self.btStopAll.setEnabled(False)
        self.btNext.setEnabled(False)
        self.btRunAll.setStyleSheet("background-color: #2ecc71; color: white; font-weight: bold;")
        self.btStart = QtWidgets.QPushButton("▶ Start scan")

        panel_layout.addWidget(self.btSendList)
        panel_layout.addWidget(self.btStart)
        panel_layout.addWidget(self.btRunAll)
        panel_layout.addWidget(self.btRunSelected)
        panel_layout.addWidget(self.btStopAll)
        panel_layout.addWidget(self.btNext)
        
        panel_layout.addStretch()
        
        dock_roi.setWidget(panel)
        self.main_win.addDockWidget(
            QtCore.Qt.DockWidgetArea.RightDockWidgetArea, dock_roi
        )
    
    # ========================================================================
    #  STATUSBAR
    # ========================================================================
    
    def _create_statusbar(self):
        """Crée la barre de statut."""
        self.statusbar = QtWidgets.QStatusBar()
        self.statusbar.setSizeGripEnabled(False)
        
        self.pxlInfo = QtWidgets.QLabel("curx=0; cury=0")
        self.roiInfo = QtWidgets.QLabel("\t\t")
        
        self.statusbar.addPermanentWidget(self.pxlInfo)
        self.statusbar.addPermanentWidget(self.roiInfo)
        
        self.main_win.setStatusBar(self.statusbar)
    
    # ========================================================================
    #  MÉTHODES PUBLIQUES
    # ========================================================================
    
    def refresh_roi_list(self, roi_data_list):
        """Met à jour l'affichage de la liste ROI."""
        self.roi_list.clear()
        for d in roi_data_list:
            nb = len(d['points'])
            txt = f"{d['name']}  |  {nb} pts  |  {d['w']:.1f}×{d['h']:.1f} µm"
            self.roi_list.addItem(txt)

    def get_selected_rois(self, roi_data_list):
        """Retourne les ROI sélectionnées dans la liste."""
        selected_indices = self.roi_list.selectedIndexes()
        selected_rois = []
        
        for index in selected_indices:
            row = index.row()
            if 0 <= row < len(roi_data_list):
                selected_rois.append(roi_data_list[row])
        
        return selected_rois

    def on_roi_selected(self):
        """Appelé quand une ROI est sélectionnée dans la liste."""
        pass

    def get_roi_data_by_name(self, name):
        # Rechercher un dictionnaire dans roi_data_list où le nom correspond
        for roi_data in self.roi_data_list:
            if roi_data['name'] == name:
                return roi_data
        return None
    
    def show_error(self, title, message):
        """Affiche une boîte d'erreur."""
        QtWidgets.QMessageBox.warning(self.main_win, title, message)
    
    def show_info(self, title, message):
        """Affiche une boîte d'info."""
        QtWidgets.QMessageBox.information(self.main_win, title, message)
    
    def get_save_filename(self, caption, directory, file_filter="Text files (*.txt)"):
        """Affiche le dialogue de sauvegarde."""
        f, _ = QtWidgets.QFileDialog.getSaveFileName(
            caption=caption, directory=directory, filter=file_filter
        )
        return f
    
    def get_open_filenames(self, caption, directory, file_filter="Text files (*.txt)"):
        """Affiche le dialogue d'ouverture (plusieurs fichiers)."""
        files, _ = QtWidgets.QFileDialog.getOpenFileNames(
            caption=caption, directory=directory, filter=file_filter
        )
        return files
    
    def set_status_message(self, message):
        """Affiche un message dans la statusbar."""
        self.statusbar.showMessage(message)
    
    def set_pixel_info(self, x, y):
        """Met à jour les infos de pixel."""
        self.pxlInfo.setText(f"curx={x:.3f}; cury={y:.3f}")
    
    def set_roi_info(self, text):
        """Met à jour les infos de ROI."""
        self.roiInfo.setText(f"\t\t{text}")
        
    def set_crio_status(self, connected: bool):
        if connected:
            
            self.statusbar.showMessage("CRIO ✓ connecté", 5000)
            
        else:
           
            self.statusbar.showMessage("CRIO ✗ non connecté", 5000)
            
        
        
        
class SaveROIDialog(QtWidgets.QDialog):
    """
    Dialogue pour configurer et sauvegarder une ROI avec métadonnées.
    """
    
    def __init__(self, parent=None, default_overlap=0.0):
        super().__init__(parent)
        self.setWindowTitle("Sauvegarder ROI")
        self.setGeometry(100, 100, 500, 400)
        
        self.roi_name = ""
        self.file_path = ""
        self.overlap_um = default_overlap
        self.dwell_us = None
        self.time_per_point_ms = None
        self.notes = ""
        
        self._create_ui()
    
    def _create_ui(self):
        """Crée l'interface du dialogue."""
        layout = QtWidgets.QVBoxLayout(self)
        
        # ── Nom de la ROI ──
        layout.addWidget(QtWidgets.QLabel("Nom de la ROI:"))
        self.edit_name = QtWidgets.QLineEdit()
        self.edit_name.setText("ROI_001")
        self.edit_name.setPlaceholderText("Ex: Zone_A, ROI_Important, etc.")
        layout.addWidget(self.edit_name)
        
        # ── Chemin de sauvegarde ──
        layout.addWidget(QtWidgets.QLabel("Chemin de sauvegarde:"))
        path_layout = QtWidgets.QHBoxLayout()
        self.edit_path = QtWidgets.QLineEdit()
        self.edit_path.setPlaceholderText("/chemin/vers/roi_name (SANS extension)")
        path_btn = QtWidgets.QPushButton("📂 Parcourir")
        path_btn.clicked.connect(self._browse_path)
        path_layout.addWidget(self.edit_path)
        path_layout.addWidget(path_btn)
        layout.addLayout(path_layout)
        
        # ── Paramètres de scan ──
        layout.addWidget(QtWidgets.QLabel("Paramètres de scan:"))
        
        # Overlap
        overlap_layout = QtWidgets.QHBoxLayout()
        overlap_layout.addWidget(QtWidgets.QLabel("Overlap (µm):"))
        self.sb_overlap = QtWidgets.QDoubleSpinBox()
        self.sb_overlap.setRange(0.0, 1000.0)
        self.sb_overlap.setValue(0.0)
        self.sb_overlap.setSingleStep(1.0)
        overlap_layout.addWidget(self.sb_overlap)
        overlap_layout.addStretch()
        layout.addLayout(overlap_layout)
        
        # Dwell
        dwell_layout = QtWidgets.QHBoxLayout()
        dwell_layout.addWidget(QtWidgets.QLabel("Dwell (µs):"))
        self.sb_dwell = QtWidgets.QSpinBox()
        self.sb_dwell.setRange(0, 100000)
        self.sb_dwell.setValue(0)
        self.sb_dwell.setSuffix(" µs")
        dwell_check = QtWidgets.QCheckBox("Actif")
        dwell_check.stateChanged.connect(
            lambda: self.sb_dwell.setEnabled(dwell_check.isChecked())
        )
        self.sb_dwell.setEnabled(False)
        dwell_layout.addWidget(self.sb_dwell)
        dwell_layout.addWidget(dwell_check)
        dwell_layout.addStretch()
        layout.addLayout(dwell_layout)
        self.dwell_check = dwell_check
        
        # Temps/point
        tpp_layout = QtWidgets.QHBoxLayout()
        tpp_layout.addWidget(QtWidgets.QLabel("Temps/point (ms):"))
        self.sb_tpp = QtWidgets.QSpinBox()
        self.sb_tpp.setRange(0, 100000)
        self.sb_tpp.setValue(0)
        self.sb_tpp.setSuffix(" ms")
        tpp_check = QtWidgets.QCheckBox("Actif")
        tpp_check.stateChanged.connect(
            lambda: self.sb_tpp.setEnabled(tpp_check.isChecked())
        )
        self.sb_tpp.setEnabled(False)
        tpp_layout.addWidget(self.sb_tpp)
        tpp_layout.addWidget(tpp_check)
        tpp_layout.addStretch()
        layout.addLayout(tpp_layout)
        self.tpp_check = tpp_check
        
        # ── Notes ──
        layout.addWidget(QtWidgets.QLabel("Notes/Commentaires:"))
        self.text_notes = QtWidgets.QTextEdit()
        self.text_notes.setPlaceholderText("Entrez vos notes ici (optionnel)")
        self.text_notes.setMaximumHeight(100)
        layout.addWidget(self.text_notes)
        
        layout.addStretch()
        
        # ── Boutons OK/Annuler ──
        btn_layout = QtWidgets.QHBoxLayout()
        btn_ok = QtWidgets.QPushButton("✓ Sauvegarder")
        btn_cancel = QtWidgets.QPushButton("✗ Annuler")
        btn_ok.clicked.connect(self._on_ok)
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)
    
    def _browse_path(self):
        """Ouvre un dialogue pour sélectionner le chemin de sauvegarde."""
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Sauvegarder ROI",
            "",
            "ROI Files (*.txt);;All Files (*)"
        )
        if path:
            # Enlever l'extension .txt si elle est présente
            if path.endswith('.txt'):
                path = path[:-4]
            self.edit_path.setText(path)
    
    def _on_ok(self):
        """Valide et ferme le dialogue."""
        # Vérifier les champs obligatoires
        name = self.edit_name.text().strip()
        path = self.edit_path.text().strip()
        
        if not name:
            QtWidgets.QMessageBox.warning(self, "Erreur", "Entrez un nom de ROI")
            return
        
        if not path:
            QtWidgets.QMessageBox.warning(self, "Erreur", "Entrez un chemin de sauvegarde")
            return
        
        # Récupérer les valeurs
        self.roi_name = name
        self.file_path = path
        self.overlap_um = self.sb_overlap.value()
        self.dwell_us = self.sb_dwell.value() if self.dwell_check.isChecked() else None
        self.time_per_point_ms = self.sb_tpp.value() if self.tpp_check.isChecked() else None
        self.notes = self.text_notes.toPlainText().strip()
        
        self.accept()