"""
main.py — Point d'entrée de l'application ROI Scan

Utilisation :
    python main.py
"""

import sys
import threading
import config
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets
import numpy as np
import pyqtgraph as pg
import re
import traceback
import os
import cv2
import time
import epics as epix
import pyqtgraph.exporters as export



# Imports des managers
from managers.instrument_manager import InstrumentManager
from managers.roi_manager import ROIManager
from managers.ui_manager import UIManager
from managers.video_manager import VideoManager
from threads.scan_thread import ScanThread
from config import Colors

from PyQt5.QtCore import QObject, pyqtSignal


class MainApp(QObject):
    """
    Application principale — orchestre tous les composants.
    """
    instruments_ready = pyqtSignal(bool)
    
    def __init__(self):
        super().__init__()
        """Initialise l'app et les managers."""
        print(f"{config.MSG_INFO} Initialisation ROI Scan...")
        
        # Créer les managers
        self.instruments = InstrumentManager()
        self.roi_manager = ROIManager()
        self.ui = UIManager()
        self.video_manager = None
        self.scan_thread = None
        
        # Initialisation asynchrone
        self._connect_signals()
        
        self.ui.current_magnification = config.DEFAULT_MAGNIFICATION
        self.instruments_ready.connect(self._on_instruments_ready)
        self._init_instruments_async()
        self._init_video()
        self.default_style = self.ui.btClearList.styleSheet()

        print(f"{config.MSG_SUCCESS} Interface démarée !")
    
    # ========================================================================
    #  INITIALISATION
    # ========================================================================
    
    def _init_instruments_async(self):
        t = threading.Thread(
            target=self._connect_instruments_and_update_ui,
            daemon=True
        )
        t.start()
        
    def _connect_instruments_and_update_ui(self):
        print(f"{config.MSG_INFO} Connexion instruments en cours...", flush=True)
        self.instruments.connect_all()
        # Émet le signal depuis le thread → reçu dans le thread Qt principal
        self.instruments_ready.emit(
            self.instruments.crio_connected
            )
    
    def _init_video(self):
        """Démarre le thread de capture vidéo."""
        self.video_manager = VideoManager(url=config.VIDEO_URL)
        self.video_manager.frame_ready.connect(self._on_frame_ready)
        self.video_manager.start()
        
        # Tenter une première capture
        try:
            frame = VideoManager.capture_single_frame(
                config.VIDEO_URL,
                timeout_ms=config.VIDEO_INIT_TIMEOUT_MS
            )
            if frame is not None:
                h_img, w_img = frame.shape[:2]
                print(f"{config.MSG_INFO} Vidéo initialisée : {w_img}×{h_img}")
                VideoManager.init_image_transform(
                    self.ui.img, self.ui.hist, w_img, h_img
                )
                self.ui.img.setImage(frame)
                scale = config.VIDEO_WINDOW_SCALE
                self.ui.main_win.resize(
                    int(w_img * scale)+300,
                    int(h_img * scale)+80
                )
            else:
                print(f"{config.MSG_WARNING} Serveur vidéo indisponible")
                self.ui.main_win.resize(config.WINDOW_WIDTH, config.WINDOW_HEIGHT)
        except Exception as e:
            print(f"{config.MSG_ERROR} Erreur init vidéo : {e}")
            self.ui.main_win.resize(config.WINDOW_WIDTH, config.WINDOW_HEIGHT)
    
    def _on_frame_ready(self, frame):
        """Appelé quand une frame vidéo est disponible."""
        try:
            hmin, hmax = self.ui.hist.getLevels()
            self.ui.img.setImage(np.rot90(frame, -1))
            self.ui.hist.setLevels(hmin, hmax)
        except Exception:
            pass
    
    # ========================================================================
    #  CONNEXIONS SIGNAUX
    # ========================================================================
    
    def _connect_signals(self):
        """Connecte tous les signaux Qt."""
        
        # ── Liste ROI ───────────────────────────────────────
        self.ui.btGetRoi.clicked.connect(self._on_save_roi)
        self.ui.btImport.clicked.connect(self._on_import_roi)
        self.ui.btSendList.clicked.connect(self._on_send_list_to_crio)
        self.ui.btVisuList.clicked.connect(self._on_visualize_roi)
        self.ui.btDelList.clicked.connect(self._on_delete_roi)
        self.ui.roi_list.currentRowChanged.connect(self._on_list_selection)
        self.ui.roi_list.doubleClicked.connect(self._on_visualize_roi)
        self.ui.btClearList.clicked.connect(self._on_clear_list)
        self.ui.btHideVisu.clicked.connect(self._on_hide_visu)
        self.ui.roi.sigRegionChanged.connect(self._on_roi_changed)
        
        # ── Run All ──────────────────────────────────────────
        self.ui.btRunSelected.clicked.connect(self._on_run_selected)
        self.ui.btRunAll.clicked.connect(self._on_run_all)
        self.ui.btStopAll.clicked.connect(self._on_stop_all)
        self.ui.btNext.clicked.connect(self._on_next_roi)
        
        # ── Toolbar ──────────────────────────────────────────
        self.ui.btVideo.clicked.connect(self._on_toggle_video)
        self.ui.btStart.clicked.connect(self._on_toggle_start_stop)
        self.ui.btRoiMode.clicked.connect(self._on_toggle_roi_mode)
        self.ui.btReset.clicked.connect(self._on_reset_free_roi)
        self.ui.cbObjectif.currentIndexChanged.connect(self._on_toggle_objective)
        self.ui.sbBeam.valueChanged.connect(self._on_change_energy)
        self.ui.sbStep.valueChanged.connect(self._on_change_step)
        self.ui.cbRoiSize.stateChanged.connect(self._on_set_roi_size)
        self.ui.sbroix.valueChanged.connect(self._on_set_roi_size)
        self.ui.sbroiy.valueChanged.connect(self._on_set_roi_size)
        self.ui.sbroiangle.valueChanged.connect(self._on_set_roi_size)
        self.ui.on_image_click = self._on_image_double_click
    
    # ========================================================================
    #  CALLBACKS — Liste ROI
    # ========================================================================
    
    def _on_import_roi(self):
        """Importe des fichiers ROI (txt ou JSON) et leurs sous-ROI éventuelles."""
        # --- Ouvrir le dialogue de fichiers ---
        file_paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
            None,  # parent None pour éviter l'erreur
            "Importer ROI(s)",
            config.ROIS_DIRECTORY,
            "ROI Files (*.json)"
        )

        if not file_paths:
            return  # Annulé ou aucun fichier sélectionné

        imported_count = 0
        
        for path in file_paths:
            # --- Cas JSON parent (contient liste des sous-ROI) ---
            if path.lower().endswith(".json"):
                try:
                    sub_paths = self.roi_manager.import_roi_from_json(path)
                    imported_count += len(sub_paths)
                    print(f"{config.MSG_SUCCESS} Importé depuis JSON : {path} → {len(sub_paths)} sous-ROI(s)")
                except Exception as e:
                    print(f"{config.MSG_ERROR} Erreur import JSON {path} : {e}")
            else:  # fichier TXT classique
                try:
                    d = self.roi_manager.load_roi_file(path)
                    if d:
                        self.roi_manager.roi_data_list.append(d)
                        imported_count += 1
                        print(f"{config.MSG_SUCCESS} Importé : {d['name']}  ({len(d['points'])} points)")
                except Exception as e:
                    print(f"{config.MSG_ERROR} Erreur import {path} : {e}")

        # --- Rafraîchir la liste des ROI ---
        self.ui.refresh_roi_list(self.roi_manager.roi_data_list)
        self.ui.set_status_message(f"Importé : {imported_count} fichier(s) ROI")
    
    def _on_send_list_to_crio(self):
        """Envoie la ROI sélectionnée au CRIO."""
        row = self.ui.roi_list.currentRow()
        if row < 0:
            return
        
        if not self.instruments.crio_connected:
            self.ui.set_status_message("❌ CRIO non connecté — envoi annulé")
            return
        
        d = self.roi_manager.roi_data_list[row]
        
        # Conversion µm → coordonnées faisceau
        points_beam = self.instruments.to_beam_coords(
            d['points'], 
            self.ui.current_magnification
        )
        
        self.instruments.send_scan_data(points_beam, d['ldx'], d['ldy'])
        self.ui.set_status_message(
            f"Envoyé : {d['name']} ({len(points_beam)} points)"
        )
    
    def _on_visualize_roi(self):
        #Supprimer les rois affichées
        self.ui.roi.hide()

        """Affiche les points + la ROI sélectionnée, supporte plusieurs ROI affichées."""
        row = self.ui.roi_list.currentRow()
        if row < 0:
            return
        #effacer les ROI et supprimer la roi active
        d = self.roi_manager.roi_data_list[row]
        name = d['name']
        
        # --- 1. Charger les points depuis les fichiers de données ---
        pts = []
        if 'files' in d and 'data_files' in d['files']:
            data_files = d['files']['data_files']
            
            for file_path in data_files:
                try:
                    # Construire le chemin complet
                    full_path = os.path.join(os.path.dirname(d.get('metadata_file', '')), file_path)
                    
                    # Charger les points
                    if os.path.exists(full_path):
                        pts_sub = np.loadtxt(full_path)
                        pts.extend(pts_sub.tolist() if pts_sub.ndim > 1 else [pts_sub.tolist()])
                        print(f"✅ Chargé {len(pts_sub)} points depuis {file_path}")
                except Exception as e:
                    print(f"❌ Erreur chargement {file_path}: {e}")
        
        # Fallback : utiliser les points du d['points'] si disponibles
        if not pts and 'points' in d:
            pts = d['points']
        
        if not pts:
            print(f"{config.MSG_ERROR} Aucun point trouvé pour {name}")
            return
        
        pts_array = np.array(pts)
        total_time = len(pts_array) * self.ui.sbTpp.value() / 2000
        self.ui.set_status_message(f"{name}: {len(pts_array)} points | Temps: {total_time:.2f}s")
        
        # --- 2. Affichage des points ---
        if len(pts_array) > 0:
            self.ui.scatter_import.setData(pos=pts_array)
            self.ui.scatter_import.show()
        
        # --- 3. Reconstruction ROI (juste pour la visualisation géométrique) ---
        roi_def = d.get("roi_definition")
        if roi_def is None:
            return
        
        roi = None
        
        try:
            roi_type = roi_def.get("type")
            
            if roi_type == "Rectangle":
                state = roi_def.get("state")
                
                roi = pg.RectROI(
                    roi_def.get("pos", [0, 0]),
                    roi_def.get("size", [1, 1]),
                    angle=roi_def.get("angle", 0)
                )
                roi.setState(state)

            elif roi_type == "Polygone":
                state=roi_def.get("state")
                pts_roi = roi_def.get("points", [])
                pos = state.get("pos",(0.0,0.0))
                if len(pts_roi) > 2:
                    roi = pg.PolyLineROI(
                        pts_roi,
                        closed=roi_def.get("closed", True),
                        angle=0
                    )
                    roi.setPos(pos[0],pos[1])
                
                else:
                    print(f"{config.MSG_ERROR} Polygone insuffisant: {len(pts_roi)} points")
                    return
                
            else:
                print(f"{config.MSG_ERROR} Type ROI inconnu: {roi_type}")
                return
            
            if roi is not None:
                self.ui.p1.addItem(roi)
                roi.setPen(pg.mkPen(Colors.line_color, width=2))
                roi.setZValue(20)
                self.ui.roi=roi
                self.ui.active_roi = roi

                if not hasattr(self.ui, "roi_visual_list"):
                    self.ui.roi_visual_list = []
                self.ui.roi_visual_list.append(roi)
            
        except Exception as e:
            print(f"{config.MSG_ERROR} Erreur affichage ROI: {e}")
            traceback.print_exc()
    
    def clear_all_visual_rois(self):
        
        """Supprime toutes les ROI affichées sur le plot."""
        for roi in getattr(self.ui, "roi_visual_list", []):
            try:
                self.ui.p1.removeItem(roi)
            except:
                pass
        self.ui.roi_visual_list = []
    
    def _on_delete_roi(self):
        """Supprime les ROI sélectionnées."""
        rows = [index.row() for index in self.ui.roi_list.selectedIndexes()]
        
        # Supprimer en ordre décroissant pour ne pas décaler les indices
        for row in sorted(rows, reverse=True):
            self.roi_manager.delete_roi(row)
        
        self.ui.refresh_roi_list(self.roi_manager.roi_data_list)
        self.ui.set_status_message(f"Supprimé : {len(rows)} ROI(s)")
    
    def _on_list_selection(self):
        """Actif/désactive les boutons selon la sélection."""
        has_sel = self.ui.roi_list.currentRow() >= 0
        self.ui.btSendList.setEnabled(has_sel)
        self.ui.btVisuList.setEnabled(has_sel)
        self.ui.btDelList.setEnabled(has_sel)
        
    def _on_clear_list(self):
        """Efface toute la liste des ROI."""
        self.roi_manager.clear_all()
        self.ui.refresh_roi_list(self.roi_manager.roi_data_list)
        self.ui.set_status_message("Liste ROI effacée")
        
    def _on_hide_visu(self):
        """Masque la visualisation des points et des tracés."""
        self.ui.scatter_import.hide()

        # Masquer toutes les ROI affichées
        if hasattr(self.ui, "roi_visual_list"):
            for roi in self.ui.roi_visual_list:
                roi.hide()  # Cacher le ROI (tracé)
            # Réinitialiser la liste des tracés
            self.ui.roi_visual_list = []  
        print(config.MSG_INFO,"Réinitialisation de l'affichage")
        self.ui.set_status_message("Visualisation masquée")       
        
    def _on_toggle_roi_mode(self):
        """Bascule ROI rect / libre."""
        
        if self.ui.btRoiMode.isChecked():
            self.ui.btRoiMode.setText("ROI: Libre")
            self.ui.roi.hide()
            self.ui.draw_points = []
            self.ui.draw_preview.hide()
            self.ui.draw_scatter.hide()
            
            # Connecter directement au ViewBox
            self.ui.p1.vb.scene().sigMouseClicked.connect(self._on_free_roi_click)
            
            
            self.ui.active_roi = None
            self.ui.set_roi_info("Mode libre : cliquez pour dessiner")
        else:
            self.ui.btRoiMode.setText("ROI: Rect")
            self.ui.roi.show()
            self.ui.draw_preview.hide()
            self.ui.draw_scatter.hide()
            self.ui.active_roi=self.ui.roi
            
            try:
                self.ui.p1.vb.scene().sigMouseClicked.disconnect(self._on_free_roi_click)
                
            except Exception as e:
                print(f"DEBUG: Erreur déconnexion : {e}")
            
            self.ui.active_roi = self.ui.roi

    def _on_free_roi_click(self, event):
        """Gère les clics pour dessiner la ROI libre."""
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        
        # Utiliser directement le ViewBox du plot
        pos = self.ui.p1.vb.mapSceneToView(event.scenePos())
        x, y = pos.x(), pos.y()
        
       
        
        if event.double():
            
            if len(self.ui.draw_points) >= 3:
                self._close_free_roi()
            return
        
        self.ui.draw_points.append((x, y))
        
        self._update_draw_preview()
        event.accept()

    def _update_draw_preview(self):
        """Met à jour la prévisualisation du dessin."""
        if not self.ui.draw_points:
            return
        xs = np.array([p[0] for p in self.ui.draw_points])
        ys = np.array([p[1] for p in self.ui.draw_points])
        
        if len(self.ui.draw_points) >= 2:
            self.ui.draw_preview.setData(xs, ys)
            self.ui.draw_preview.show()
        else:
            self.ui.draw_preview.hide()
        
        self.ui.draw_scatter.setData(pos=np.array(self.ui.draw_points))
        self.ui.draw_scatter.show()

    def _close_free_roi(self):
        """Ferme le polygone et crée la PolyLineROI."""
        if len(self.ui.draw_points) < 3:
            return
        
        self.ui.roi_free = pg.PolyLineROI(self.ui.draw_points, closed=True, 
                                           pen=pg.mkPen('c', width=2))
        self.ui.roi_free.setZValue(10)
        self.ui.p1.addItem(self.ui.roi_free)
        self.ui.active_roi = self.ui.roi_free
        
        self.ui.draw_preview.hide()
        self.ui.draw_scatter.hide()
        self.ui.draw_points = []
        
        try:
            self.ui.p1.vb.scene().sigMouseClicked.disconnect(self._on_free_roi_click)
        except:
            pass
    
    def _on_reset_free_roi(self):
        """Réinitialise complètement : ROI active = rectangle par défaut + clear toutes les ROI."""

        # --- masquer visu (points) ---
        self._on_hide_visu()

        # --- reset ROI active ---
        self.ui.active_roi = None

        # --- supprimer ROI libre ---
        if self.ui.roi_free is not None:
            try:
                self.ui.p1.removeItem(self.ui.roi_free)
            except:
                pass
            self.ui.roi_free = None

        # --- supprimer TOUTES les ROI visualisées ---
        if hasattr(self.ui, "roi_visual_list"):
            for roi in self.ui.roi_visual_list:
                if roi is not None:
                    try:
                        self.ui.p1.removeItem(roi)
                    except:
                        pass
            self.ui.roi_visual_list.clear()

        # 🔥 IMPORTANT : supprimer aussi toute ROI active autre que self.ui.roi
        for item in list(self.ui.p1.items):
            try:
                if isinstance(item, (pg.RectROI, pg.PolyLineROI)) and item is not self.ui.roi:
                    self.ui.p1.removeItem(item)
            except:
                pass

        # --- reset dessin libre ---
        self.ui.draw_points = []
        self.ui.draw_preview.hide()
        self.ui.draw_scatter.hide()

        try:
            self.ui.p1.vb.scene().sigMouseClicked.disconnect(self._on_free_roi_click)
        except:
            pass

        # --- reset mode ---
        self.ui.btRoiMode.setChecked(False)
        self.ui.btRoiMode.setText("ROI: Rect")

        # --- recréer ROI rectangle propre ---
        if self.ui.cbRoiSize.isChecked():
            width = self.ui.sbroix.value()
            height = self.ui.sbroiy.value()
            angle = self.ui.sbroiangle.value()
        else:
            width = config.DEFAULT_ROI_WIDTH
            height = config.DEFAULT_ROI_HEIGHT
            angle = 0

        # 🔥 reset complet (important si state modifié avant)
        self.ui.p1.removeItem(self.ui.roi)

        self.ui.roi = pg.RectROI([-width/2, -height/2], [width, height], angle=angle)
        self.ui.roi.setPen(pg.mkPen(Colors.line_color, width=2))
        self.ui.p1.addItem(self.ui.roi)

        # --- remettre active ---
        self.ui.active_roi = self.ui.roi

        self.ui.set_roi_info("ROI réinitialisée (rectangle par défaut)")
        
    def _on_roi_changed(self):
        """Met à jour l'angle quand la ROI est modifiée."""
        self.ui.roi_angle = self.ui.roi.angle()

        width,height=self.ui.roi.size()
        self.ui.set_status_message(f'ROI : {width:.1f}x{height:.1f} µm | Angle : {self.ui.roi.angle():.1f}°')
        
    def _on_instruments_ready(self, crio_ok):       
        self.ui.set_crio_status(crio_ok)
        if crio_ok:
            print(f"{config.MSG_SUCCESS} Prêt ! CRIO=✓")
            
        else:
            print(f"{config.MSG_WARNING} CRIO non connecté — vérifiez la connexion réseau")
            
    def _on_image_double_click(self,event):
        if event.double():
            pos = self.ui.p1.vb.mapSceneToView(event.scenePos())

            # inversion du transform de l'image
            inv, ok = self.ui.img.transform().inverted()
            if not ok:
                return

            pt = inv.map(pos)

            sensor_x = pt.x()
            sensor_y = pt.y()
            centered_x = sensor_x - config.SENSOR_WIDTH / 2
            centered_y = -(sensor_y - config.SENSOR_HEIGHT / 2)

            stage_X, stage_Y, stage_Z = self.instruments.get_stage_position()

            # récupère l'objectif courant via caget
            obj_index = epix.caget(config.ACTUAL_MAGNIFICATION)

            if obj_index == 0:
                sizex, sizey = config.SCAN_SIZE_X_20X, config.SCAN_SIZE_Y_20X
            elif obj_index == 1:
                sizex, sizey = config.SCAN_SIZE_X_4X, config.SCAN_SIZE_Y_4X
            else:
                print("DEBUG: no objective found)")

            print(sizex,sizey)
            Motor_X = stage_X + centered_x * (sizex / config.SENSOR_WIDTH) / 1000
            Motor_Y = stage_Y - centered_y * (sizey / config.SENSOR_HEIGHT) / 1000
            self.instruments.move_stage(Motor_X,Motor_Y,stage_Z)
            self.ui.set_status_message(f"Moving to |X: {Motor_X:.2f} | Y {Motor_Y:.2f} | Z {stage_Z:.2f}")

    # ========================================================================
    #  CALLBACKS — Run All
    # ========================================================================
    
    def _on_run_all(self):
        
        """Lance le parcours auto des ROI."""
        if not self.roi_manager.roi_data_list:
            print("DEBUG: liste ROI vide - run canceled")
            return
        
        self.ui.btRunAll.setEnabled(False)
        self.ui.btStopAll.setEnabled(True)
        self.ui.btNext.setEnabled(True)
        self.ui.btStopAll.setStyleSheet("background-color: #f1c40f; color: white; font-weight: bold;")
        self.ui.btRunAll.setStyleSheet(self.default_style)
        

        #Temps par point divisé par 2 à cause de l'aller retour
        self.scan_thread = ScanThread(
            list(self.roi_manager.roi_data_list),
            self.instruments,
            self.ui.sbDwtime.value(),
            self.ui.sbTpp.value() * 1000/2,
            magnification=self.ui.current_magnification
        )
        self.scan_thread.log.connect(self.ui.set_status_message)
        self.scan_thread.finished.connect(self._on_run_all_finished)
        self.scan_thread.start()
    
    def _on_run_selected(self):
       
        self.ui.btRunAll.setEnabled(False)
        self.ui.btStopAll.setEnabled(True)
        self.ui.btNext.setEnabled(True)
        self.ui.btStopAll.setStyleSheet("background-color: #f1c40f; color: white; font-weight: bold;")
        selected_rois = self.ui.get_selected_rois(self.roi_manager.roi_data_list)

        # Lancer le thread avec la ROI sélectionnée seulement
        #Temps par point divisé par 2 à cause de l'aller retour
        self.scan_thread = ScanThread(
            list(selected_rois), 
            self.instruments,
            self.ui.sbDwtime.value(),
            self.ui.sbTpp.value() * 1000/2,
            magnification=self.ui.current_magnification
        )
        
        # Connexion des signaux
        self.scan_thread.log.connect(self.ui.set_status_message)
        self.scan_thread.finished.connect(self._on_run_all_finished)
        
        # Démarrer le thread
        self.scan_thread.start()
    
    def _on_stop_all(self):
        """Arrête le parcours auto."""
        if self.scan_thread:
            self.scan_thread.stop_all()
    
    def _on_next_roi(self):
        """Passe à la ROI suivante."""
        if self.scan_thread and self.scan_thread.isRunning():
            self.scan_thread.skip()
    
    def _on_run_all_finished(self):
        """Fin du parcours auto."""
        self.ui.btRunAll.setEnabled(True)
        self.ui.btStopAll.setEnabled(False)
        self.ui.btNext.setEnabled(False)
        self.ui.btStopAll.setStyleSheet(self.default_style)
        self.ui.btRunAll.setStyleSheet("background-color: #2ecc71; color: white; font-weight: bold;")
    
    # ========================================================================
    #  CALLBACKS — Toolbar
    # ========================================================================
    
    def _on_toggle_video(self):
        """Bascule pause/reprise vidéo."""
        if self.ui.btVideo.isChecked():
            self.ui.btVideo.setText("⏸ Live")
            if self.video_manager:
                self.video_manager.resume()
        else:
            self.ui.btVideo.setText("▶ Live")
            if self.video_manager:
                self.video_manager.pause()
                
 
    def _on_toggle_objective(self, index):
        self.ui.current_magnification=self.ui.cbObjectif.currentText()
        if index==0:
            sizex = config.SCAN_SIZE_X_4X
            sizey = config.SCAN_SIZE_Y_4X
            epix.caput(config.ACTUAL_MAGNIFICATION,1)
        elif index==1:
            sizex = config.SCAN_SIZE_X_10X
            sizey = config.SCAN_SIZE_Y_10X
            #epix.caput(config.ACTUAL_MAGNIFICATION,1)
        else:
            sizex = config.SCAN_SIZE_X_20X
            sizey = config.SCAN_SIZE_Y_20X
            epix.caput(config.ACTUAL_MAGNIFICATION,0)


        # Mettre à jour la transformation image vidéo (délégué à ui_manager)
        self.ui.update_image_transform(sizex, sizey)
        
    
    def _on_toggle_start_stop(self):
        """Bascule scan on/off."""
        print(f"DEBUG crio_connected={self.instruments.crio_connected}")
        self.default_style = self.ui.btClearList.styleSheet()
        if not self.instruments.crio_connected:
            print("DEBUG: CRIO non connecté")
            return
        
        if self.instruments.is_scanning:
            self.instruments.stop_scan()
            self.ui.btStart.setText("▶ Start scan")
            self.ui.btStart.setStyleSheet(self.default_style)
        else:
            self.ui.btStart.setText("⏹ Stop scan")
            self.instruments.start_scan()
            self.ui.btStart.setStyleSheet("background-color: #f1c40f; color: white; font-weight: bold;")
            
    
    def _on_save_roi(self):
        """Sauvegarde la ROI courante."""
        if self.ui.active_roi == None:
            self.ui.set_status_message(f"Sauvegarde impossible _ Aucune roi active")
            return
        
        # Générer un nom par défaut avec incrément automatique
        rois_dir = "rois"
        existing_names = {d['name'].replace('.txt', '') for d in self.roi_manager.roi_data_list}
        
        if os.path.exists(rois_dir):
            for f in os.listdir(rois_dir):
                if f.endswith('.txt'):
                    nom = f.replace('.txt', '')
                    # Capturer aussi ROI_001_sub01 → extraire ROI_001
                    match = re.match(r'^(ROI_\d+)', nom)
                    if match:
                        existing_names.add(match.group(1))
        
        counter = 1
        while True:
            candidate = f"ROI_{counter:03d}"
            if candidate not in existing_names:
                break
            counter += 1
        default_name = candidate
        
        roi_name, ok = QtWidgets.QInputDialog.getText(
            self.ui.main_win, "Nom de la ROI", "Entrez le nom:", 
            QtWidgets.QLineEdit.EchoMode.Normal, default_name  # ← nom suggéré automatiquement
        )
        
        if not ok or not roi_name:
            return
        
        if not os.path.exists(rois_dir):
            os.makedirs(rois_dir)
        
        print(f'[{time.strftime("%H:%M:%S")}] Calculating scan..')

        file_path = os.path.join(rois_dir, roi_name)
        stage_X,stage_Y,stage_Z=self.instruments.get_stage_position()
        try:
            # Enregistrement de l'image correspondante
            frame = VideoManager.capture_single_frame(config.VIDEO_URL, timeout_ms=config.VIDEO_INIT_TIMEOUT_MS)
            if frame is not None:
                cv2.imwrite(file_path + ".jpg", frame)
                exporter = export.ImageExporter(self.ui.p1)
                exporter.export(file_path + "_roi.png")

            # Sauvegarde ROI
            result = self.roi_manager.save_roi(
                roi_item=self.ui.active_roi,
                output_path=file_path,
                roi_name=roi_name,
                angle=self.ui.roi_angle,
                overlap_um=self.ui.sbOverlap.value(),
                dwell_us=self.ui.sbDwtime.value() or None,
                time_per_point_ms=self.ui.sbTpp.value() or None,
                notes="",
                stage_X=stage_X, stage_Y=stage_Y, stage_Z=stage_Z
            )

            # --- Importer les sous-ROI si JSON disponible ---
            if 'metadata_file' in result and os.path.exists(result['metadata_file']):
                sub_paths = self.roi_manager.import_roi_from_json(result['metadata_file'])
                if not sub_paths:  # fallback: charger les fichiers txt classiques
                    for txt_file in result['txt_files']:
                        roi_data = self.roi_manager.load_roi_file(txt_file)
                        if roi_data:
                            self.roi_manager.roi_data_list.append(roi_data)
            else:
                # fallback: charger les fichiers txt classiques
                for txt_file in result['txt_files']:
                    roi_data = self.roi_manager.load_roi_file(txt_file)
                    if roi_data:
                        self.roi_manager.roi_data_list.append(roi_data)

            self.ui.refresh_roi_list(self.roi_manager.roi_data_list)
            last_row = len(self.roi_manager.roi_data_list) - 1
            self.roi_manager.selected_roi = self.roi_manager.select_roi(last_row)
            self.ui.roi_list.setCurrentRow(last_row)
            print(f"[Save] ✓ {roi_name} sauvegardée et ajoutée")

        except Exception as e:
            traceback.print_exc()
            print(f"[Save] ✗ Erreur: {e}")
    
    def _on_send_to_crio(self):
        """Envoie les points de la ROI courante au CRIO."""
        angle = self.ui.roi_angle
                
        points = self.roi_manager.get_points_in_roi(self.ui.active_roi,angle=angle)
        points=self.instruments.to_beam_coords(points,self.ui.current_magnification)
        if not points:
            self.ui.show_error("Erreur", "Aucun point dans la ROI")
            return
        points_ar = self.roi_manager.make_aller_retour(points)
        ldx, ldy = self.roi_manager.points_to_grid(points_ar, self.roi_manager.step)
        #print("DEBUG: ",np.max(ldx),np.max(ldy))
        self.instruments.send_scan_data(points_ar, ldx, ldy)
        self.ui.set_status_message(f"Envoyé : {len(points_ar)} points")
    
    def _on_change_energy(self, value):
        """Change l'énergie du faisceau."""
        self.instruments.set_energy(value)
    
    def _on_change_step(self, value):
        """Change le pas du maillage."""
        self.roi_manager.set_step(value)

    def _on_set_roi_size(self):
        if self.ui.cbRoiSize.isChecked():
            width=self.ui.sbroix.value()
            height=self.ui.sbroiy.value()
            angle=self.ui.sbroiangle.value()
            self.ui.roi.setPos([-width/2,-height/2])
            self.ui.roi.setSize([width,height])
            self.ui.roi.setAngle(-angle)
            
    def draw_roi_from_definition(self, roi_def):
        """Dessine une ROI (rect ou polygone) depuis roi_definition."""
        
        if roi_def is None:
            return None

        if roi_def.get("state") is not None:
            roi = pg.RectROI([0, 0], [1, 1])
            roi.setState(roi_def["state"])

        elif roi_def["type"] == "Rectangle":
            roi = pg.RectROI(
                roi_def["pos"],
                roi_def["size"],
                angle=roi_def.get("angle", 0)
            )

        elif roi_def["type"] == "Polygone":
            roi = pg.PolyLineROI(
                roi_def["points"],
                closed=roi_def.get("closed", True)
            )
        else:
            return None

        roi.setPen(pg.mkPen(Colors.point_color, width=2))
        roi.setZValue(20)

        self.ui.p1.addItem(roi)
        return roi
    
    # ========================================================================
    #  NETTOYAGE
    # ========================================================================
    
    def cleanup(self):
        """Nettoyage à la fermeture."""
        print(f"{config.MSG_INFO} Fermeture...")
        
        # Arrêter le scan en cours
        if self.scan_thread and self.scan_thread.isRunning():
            self.scan_thread.stop_all()
            self.scan_thread.wait()
        
        # Arrêter la vidéo
        if self.video_manager:
            self.video_manager.stop()
        
        # Déconnecter instruments
        self.instruments.disconnect()
        
        print(f"{config.MSG_SUCCESS} Fermeture complète")
    
    def run(self):
        try:
            sys.exit(QtWidgets.QApplication.instance().exec())
        except SystemExit:
            pass


# ============================================================================
#  MAIN
# ============================================================================

if __name__ == "__main__":
    app = MainApp()
    
    # Intercepter la fermeture
    def closeEvent(event):
        app.cleanup()
        event.accept()
    
    app.ui.main_win.closeEvent = closeEvent
    
    try:
        app.run()
    except KeyboardInterrupt:
        print(f"\n{config.MSG_WARNING} Interruption utilisateur")
        app.cleanup()
        sys.exit(0)
