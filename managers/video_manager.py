"""
managers/video_manager.py

Thread de capture vidéo asynchrone — ne bloque pas l'interface.
"""

import cv2
import numpy as np
from pyqtgraph.Qt import QtCore
import config

import time

class VideoManager(QtCore.QThread):
    """
    Thread de capture vidéo depuis un serveur MJPEG.
    
    Signaux :
        frame_ready : émis quand une frame est prête (np.ndarray)
    
    Responsabilité unique : capture asynchrone sans bloquer l'UI.
    """
    
    # Signal Qt — émet une frame numpy quand disponible
    frame_ready = QtCore.pyqtSignal(np.ndarray)
    
    def __init__(self, url=config.VIDEO_URL, parent=None):
        """
        Initialise le gestionnaire vidéo.
        
        Args:
            url : URL du serveur MJPEG
            parent : widget parent (optionnel)
        """
        super().__init__(parent)
        self.url = url
        self.running = True
        self.paused = False
        print(f"{config.MSG_INFO} VideoManager prêt — URL: {self.url}")
    
    def run(self):
        """
        Boucle de capture vidéo (exécutée dans le thread).
        
        Capture une frame toutes les X ms (config.VIDEO_CAPTURE_INTERVAL_MS).
        Émet le signal frame_ready quand une frame est prête.
        """
        while self.running:
            if not self.paused:
                try:
                    cap = cv2.VideoCapture(self.url)
                    ret, data = cap.read()
                    cap.release()
                    
                    if ret and data is not None:
                        # Émettre le signal avec la frame
                        self.frame_ready.emit(data)
                    else:
                        print(f"{config.MSG_WARNING} Capture vidéo échouée")
                
                except Exception as e:
                    print(f"{config.MSG_WARNING} Erreur vidéo : {e}")
            
            # Intervalle entre captures
            #self.sleep(config.VIDEO_CAPTURE_INTERVAL_MS)
            time.sleep(config.VIDEO_CAPTURE_INTERVAL_MS*.001)
    
    def pause(self):
        """Pause la capture vidéo."""
        self.paused = True
    
    def resume(self):
        """Reprend la capture vidéo."""
        self.paused = False
    
    def toggle_pause(self):
        """Bascule pause/reprise."""
        if self.paused:
            self.resume()
        else:
            self.pause()
    
    def is_paused(self):
        """Retourne True si pausé."""
        return self.paused
    
    def stop(self):
        """Arrête le thread proprement."""
        self.running = False
        print(f"{config.MSG_INFO} Arrêt VideoManager...")
        self.wait()
        print(f"{config.MSG_SUCCESS} VideoManager arrêté")
    
    # ========================================================================
    #  CALIBRATION IMAGE (optionnel)
    # ========================================================================
    
    @staticmethod
    def init_image_transform(img_item, hist_item, video_width, video_height):
        """
        Initialise la transformation image dans la fenêtre pyqtgraph.
        
        Args:
            img_item : pg.ImageItem
            hist_item : pg.HistogramLUTItem
            video_width : largeur capteur (pixels)
            video_height : hauteur capteur (pixels)
        """
        from pyqtgraph.Qt import QtGui
        
        sizex = config.SCAN_SIZE_X_20X
        sizey = config.SCAN_SIZE_Y_20X
        
        tr = QtGui.QTransform()
        tr.translate(-sizex / 2, -sizey / 2)
        tr.scale(sizex / video_width, sizey / video_height)
        img_item.setTransform(tr)
        hist_item.setLevels(0, 255)
        
        print(f"{config.MSG_SUCCESS} Image initialisée : {video_width}×{video_height}")
    
    @staticmethod
    def capture_single_frame(url, timeout_ms=config.VIDEO_INIT_TIMEOUT_MS):
        """
        Capture une seule frame pour initialisation (test connexion).
        
        Args:
            url : URL du serveur vidéo
            timeout_ms : timeout en ms
        
        Returns:
            numpy.ndarray ou None
        """
        try:
            cap = cv2.VideoCapture(url)
            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, timeout_ms)
            ret, frame = cap.read()
            cap.release()
            
            if ret and frame is not None:
                return frame
        except Exception as e:
            print(f"{config.MSG_WARNING} Erreur capture init : {e}")
        
        return None
