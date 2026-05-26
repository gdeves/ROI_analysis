"""
managers/instrument_manager.py

Gère la connexion et le contrôle des instruments physiques.
VERSION RÉPARÉE : imports depuis les dossiers locaux
"""

import config
import numpy as np

# Imports depuis les dossiers locaux du projet
from instruments.CRionScanner import CRionScanner
from instruments.XYZ import XYZStage
#from managers.acquisition import Acquisition


class InstrumentManager:
    """
    Gère toutes les connexions aux instruments :
    - Scanner CRIO
    - Stage XYZ
    - Acquisition (capteur)
    
    Responsabilité unique : interface vers les appareils physiques.
    """
    
    def __init__(self):
        """Initialise les références aux appareils (sans connexion)."""
        self.scanner = CRionScanner()
        self.crio_connected = False
        self.stage_connected = False
        self.energy_mev = config.CRIO_ENERGY_MEV
        self.stage=None
        self.is_scanning = False

    
    # ========================================================================
    #  CONNEXIONS
    # ========================================================================
    
    def connect_all(self):
        self.crio_connected = False
               
        try:
            self.scanner.connect(
                config.CRIO_HOST,
                config.CRIO_PORT1,
                config.CRIO_PORT2
            )
            self.crio_connected = True
            print(f"{config.MSG_SUCCESS} CRIO connecté")
        except Exception as e:
            print(f"{config.MSG_WARNING} CRIO connexion échouée : {e}")
            self.crio_connected = False
        try:
            self.stage = XYZStage()
            self.stage_connected = True
            print(f"{config.MSG_SUCCESS} Stage connecté")
        except Exception as e:
            self.stage = None
            self.stage_connected = False
            print(f"{config.MSG_WARNING} Stage connexion échouée : {e}")

        
    def disconnect(self):
        """Déconnecte tous les appareils."""
        try:
            self.scanner.disconnect()
            print(f"{config.MSG_SUCCESS} CRIO déconnecté")
        except Exception as e:
            print(f"{config.MSG_WARNING} Erreur déconnexion CRIO : {e}")
    
    # ========================================================================
    #  SCANNER CRIO
    # ========================================================================
    
    def send_scan_data(self, points, ldx, ldy):
        """
        Envoie les données de scan au CRIO.
        
        Args:
            points : liste de tuples (x, y) — coordonnées physiques
            ldx : liste d'indices digitaux X
            ldy : liste d'indices digitaux Y
        """
        if not self.crio_connected:
            print(f"{config.MSG_ERROR} CRIO non connecté — envoi annulé")
            return False
        
        
        self.scanner.resetScanData()
        
        for (px, py) in points:
            # Calibration : conversion faisceau
            self.scanner.addPointAnalog((px), (py))
        
        for c in range(len(points)):
            self.scanner.addPointDigital(ldx[c], ldy[c])
            self.scanner.addParameterConstantTime()
        
        self.scanner.sendScanData()
        print(f"{config.MSG_SUCCESS} {len(points)} points envoyés au CRIO")
    
    def start_scan(self):
        if not self.crio_connected:
            print(f"{config.MSG_ERROR} CRIO non connecté — start annulé")
            return
        self.scanner.start()
        self.is_scanning = True
        print(f"{config.MSG_INFO} msg to CRIO : Start Scan")
    
    def stop_scan(self):
        if not self.crio_connected:
            print(f"{config.MSG_ERROR} CRIO non connecté — stop annulé")
            return
        self.scanner.stop()
        self.is_scanning = False
        print(f"{config.MSG_INFO} msg to CRIO : Stop Scan")        
    
    def set_energy(self, energy_mev):
        """
        Définit l'énergie du faisceau (MeV).
        
        Args:
            energy_mev : énergie en MeV (ex: 3.0)
        """
        self.energy_mev = energy_mev
        self.scanner.setEnergy(round(energy_mev, 3))
        print(f"{config.MSG_INFO} Énergie = {energy_mev} MeV")
    
    def set_scan_speed(self, dwtime_us):
        """
        Définit la vitesse de balayage (dwell time).
        
        Args:
            dwtime_us : temps de dwell en microsecondes
        """
        self.scanner.setScanSpeed(int(dwtime_us))
    
    def set_nb_scan(self, nb_scan):
        """
        Définit le nombre de scans.
        
        Args:
            nb_scan : nombre de scans (-1 = infini)
        """
        self.scanner.setNbScan(str(nb_scan))
        
    def to_beam_coords(self, points, magnification='20x'):
        """
        Convertit des coordonnées µm ROI en coordonnées faisceau (steps analogiques).
        """
        m = config.CALIBRATION_MATRIX
        rotation_matrix = np.array([
            [m['a'], m['b']],
            [m['c'], m['d']]
        ])
        offset = np.array([m['e'], m['f']])
        
        if magnification == '4x':
            cx = config.SCAN_SIZE_X_4X / 2
            cy = config.SCAN_SIZE_Y_4X / 2
        else:  # 20x
            cx = config.SCAN_SIZE_X_20X / 2
            cy = config.SCAN_SIZE_Y_20X / 2
        
        center = np.array([cx, cy])
        
        return [
            tuple(rotation_matrix @ (np.array([px, py]) + center) + offset)
            for (px, py) in points
        ]
    
    def getStatus(self):
        self.scanner.send("000018GET SCANNER STATUS")
        msg=""
        cnt=0
        while(msg.find('SCANNER STATUS') == -1 and cnt < 10000):
            taille = int(self.scanner.clientReception.recv(6))
            msg = self.scanner.clientReception.recv(taille).decode()
            cnt+=1
        
        if cnt==9999:
            msg="No status received"
        
        return msg

    def isCRIOavailable(self):
        try:
            available=True
            self.scanner.send("000018GET SCANNER STATUS")
            msg=""
            cnt=0
            while(msg.find('SCANNER STATUS') == -1 and cnt < 10000):
                taille = int(self.scanner.clientReception.recv(6))
                msg = self.scanner.clientReception.recv(taille).decode()
                cnt+=1
            
            if cnt==9999:
                msg="No status received"
                available=False
        except Exception as e:
            available=False
        return available
    
    # ========================================================================
    #  STAGE XYZ
    # ========================================================================
    
    def move_stage(self, x, y, z):
        """
        Déplace le stage à la position (x, y, z).
        
        Args:
            x, y, z : coordonnées cibles en mm (généralement)
        """
        self.stage.moveAXYZ(x, y, z)
        print(f"{config.MSG_INFO} Absolute move → ({x}, {y}, {z})")
    
    def get_stage_position(self):
        """
        Retourne la position actuelle du stage.
        
        Returns:
            tuple (x, y, z) — position réelle
        """
        try:
            return self.stage.getXYZ()
        except Exception as e:
            print(f"{config.MSG_WARNING} Erreur lecture stage : {e}")
            return (0, 0, 0)
    

    
    # ========================================================================
    #  STATUS
    # ========================================================================
    
    def is_connected(self):
        """Retourne True si tous les appareils sont connectés."""
        return self.crio_connected
    
    def get_status_string(self):
        """Retourne un résumé du statut de connexion."""
        status = "Statut instruments :\n"
        status += f"  CRIO : {'✓' if self.scanner else '✗'}\n"
        status += f"  Stage : {'✓' if self.stage else '✗'}\n"
        status += f"  Acquisition : {'✓' if self.acquisition else '✗'}\n"
        status += f"  Énergie : {self.energy_mev} MeV"
        return status