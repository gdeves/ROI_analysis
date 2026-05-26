"""
threads/scan_thread.py

Thread de scan automatique — parcourt la liste des ROI et les scanne.
"""

import time
import math
from pyqtgraph.Qt import QtCore
import config
from managers.log_manager import RunLogger




class ScanThread(QtCore.QThread):
    """
    Parcourt la liste des ROI et les scanne automatiquement.
    
    Étapes pour chaque ROI :
        1. Déplace le stage à (xPE, yPE, zPE)
        2. Attend le délai de déplacement
        3. Envoie les points au CRIO
        4. Lance le scan et attend fin
    
    Signaux :
        log : message de statut
        finished : scan terminé
    
    Responsabilité unique : orchestrer le scan automatique sans bloquer l'UI.
    """
    
    # Signaux Qt
    log = QtCore.pyqtSignal(str)        # Message de log
    finished = QtCore.pyqtSignal()      # Fin du scan
  

    def __init__(self, roi_list, instruments, dwtime_us, tpp_us, 
                 parent=None, magnification='20x'):
        """
        Initialise le thread de scan.
        
        Args:
            roi_list : liste de dicts ROI (chacun avec 'points', 'ldx', 'ldy', 'xPE', 'yPE', 'zPE')
            instruments : InstrumentManager
            dwtime_us : dwell time en microsecondes
            tpp_us : temps par point en microsecondes (ms × 1000)
            move_delay_s : délai d'attente après déplacement stage (s)
            parent : widget parent
        """
        super().__init__(parent)
        self.roi_list = roi_list
        self.instruments = instruments
        self.dwtime_us = dwtime_us
        self.tpp_us = tpp_us
        self.magnification=magnification
        self.running = True
        self._skip = False  # True si on veut passer au ROI suivant
        self.nb_scan=1
        
    def run(self):
        """
        Boucle principale du scan (exécutée dans le thread).
        
        Parcourt chaque ROI, déplace le stage, envoie les données et scanne.
        """
        logger = RunLogger(config.LOG_DIRECTORY)
        nb_total = len(self.roi_list)
        
        #Arrondir le nombre de balayage à l'entier supérieur pour respecter le temps par point min.
        self.nb_scan = math.ceil(self.tpp_us / self.dwtime_us)

        #paramètres de scans constants
        self.instruments.set_scan_speed(self.dwtime_us)
        self.instruments.set_nb_scan(self.nb_scan)
        
        for i, roi_dict in enumerate(self.roi_list):
            # Arrêt demandé
            if not self.running:
                self.log.emit("Run All interrompu")
                break
            
            # Extraction des données ROI
            name = roi_dict.get('name', f'ROI_{i}')
            points = roi_dict['points']
            ldx = roi_dict['ldx']
            ldy = roi_dict['ldy']
            nb_pts = len(points)
            logger.log_roi_start(name,self.nb_scan*self.dwtime_us/500)
            # Paramètres scan

            t_scan = nb_pts * self.nb_scan * self.dwtime_us /1e6  # durée en secondes
            
            # ================================================================
            #  1. DÉPLACEMENT STAGE
            # ================================================================
            
            x = roi_dict.get('xPE', 0.0)
            y = roi_dict.get('yPE', 0.0)
            z = roi_dict.get('zPE', 0.0)
            
            self.instruments.move_stage(x, y, z)
            
            # Vérifier la position réelle
            gx, gy, gz = self.instruments.get_stage_position()
            timestamp = time.strftime("%H:%M:%S")
            msg = f'[{timestamp}] Position réelle : x={gx:.3f}  y={gy:.3f}  z={gz:.3f}'
            print(msg)
            
            if not self.running:
                logger.log_roi_end("STOP")
                break
            
            # ================================================================
            #  2. ENVOI POINTS AU CRIO
            # ================================================================
            
            self.log.emit(f"[{i+1}/{nb_total}] {name} — envoi {nb_pts} points CRIO...")
            print(f'[{timestamp}] Envoi {nb_pts} points au CRIO - Coord. Faisceau')
            points_beam = self.instruments.to_beam_coords(points, self.magnification)
            self.instruments.send_scan_data(points_beam, ldx, ldy)
            
            # Attendre que le CRIO ait bien reçu
            time.sleep(config.THREAD_CRIO_TIMEOUT)
            
            # ================================================================
            #  3. PARAMÈTRES ET LANCEMENT SCAN
            # ================================================================
            

            self.instruments.start_scan()
            
            timestamp = time.strftime("%H:%M:%S")
            msg = (f"[{i+1}/{nb_total}] {name} — scan : {nb_pts} pts × "
                   f"{self.nb_scan} scans × {self.dwtime_us}µs = {t_scan:.1f}s")
            self.log.emit(msg)
            print(f'[{timestamp}] {msg}')
            
            # ================================================================
            #  4. ATTENTE DURÉE CALCULÉE
            # ================================================================
            
            self._skip = False
            #Ajouter 3s au temps calculé pour laisser finir le scan
            t_end = time.time() + t_scan
            check_crio=0
            while self.running and not self._skip and time.time() < t_end:
                check_crio+=1
                time.sleep(config.THREAD_REFRESH_TIME)  # Vérifier tous les 200 ms si le temps total est écoulé
                if check_crio%1500==1: # Envoi d'un message au CRIO toutes les 300s pour le maintenir éveillé
                    msg=self.instruments.isCRIOavailable()
                    if not msg:
                        print(f'[{time.strftime("%H:%M:%S")}] CRIO connexion lost')

            if self._skip:
                print(f'[{timestamp}] ⏭ Next ROI')
                logger.log_roi_end("SKIPPED")
            else:
                timestamp = time.strftime("%H:%M:%S")
                print(f'[{timestamp}] Scan {name} terminé')
                logger.log_roi_end("OK")
                #print(f'[{timestamp}] CRIO connecté: {self.instruments.isCRIOavailable()}')

            #Abort if CRIO unavailable
            if not self.instruments.isCRIOavailable():
                i=nb_total
                msg="ABORT Acquisition: no CRIO connexion ."
                print(f'[{time.strftime("%H:%M:%S")}] {msg}')
                break

            if (i+1)<nb_total:
                print("Waiting 10s...")
                time.sleep(config.THREAD_TIME_BETWEEN_SCAN/1000)
                
        # ====================================================================
        #  FIN
        # ====================================================================
        
        msg = ("✅ End of acquisition" if self.running 
               else "Ready!")
        self.log.emit(msg)
        print(f'[{time.strftime("%H:%M:%S")}] {msg}')
        
        self.finished.emit()
    
    # ========================================================================
    #  CONTRÔLE
    # ========================================================================
    
    def skip(self):
        """
        Arrête le scan courant et passe au ROI suivant.
        """
        self._skip = True
        self.instruments.stop_scan()
        #print(f"{config.MSG_INFO} Skip : passage au ROI suivant")
    
    def stop_all(self):
        """
        Arrête complètement le Run All (pas de ROI suivant).
        """
        self.running = False
        self.instruments.stop_scan()
        print(f"{config.MSG_WARNING} ⏹ Abort acquisition : please wait...")
    
    def is_running(self):
        """Retourne True si le scan est en cours."""
        return self.running

