"""
managers/roi_manager.py

Gère tous les calculs et opérations sur les ROI.
Aucune dépendance Qt — testable indépendamment.
"""

import numpy as np
import pyqtgraph as pg
from shapely.geometry import Point, Polygon
import os
import config
from datetime import datetime
import json


class ROIManager:
    """
    Gère toutes les opérations sur les ROI :
    - Calcul du maillage virtuel
    - Point-in-polygon (Shapely)
    - Mode aller-retour
    - Découpe en sous-ROI si > 256×256
    - Import/export fichiers
    
    """
    
    def __init__(self):
        """Initialise le manager."""
        self.roi_data_list = []
        self.step = config.DEFAULT_STEP_UM
        self.selected_roi = None
    
    # ========================================================================
    #  PARAMÈTRES
    # ========================================================================
    
    def set_step(self, step):
        """
        Définit la taille du pixel/pas du maillage (µm).
        
        Args:
            step : taille en µm (ex: 1.0)
        """
        self.step = step
        print(f"{config.MSG_INFO} Pas maillage = {step} µm")
    
    # ========================================================================
    #  GÉOMÉTRIE ROI
    # ========================================================================
    
    @staticmethod
    def get_roi_corners(roi_item):
        """
        Retourne les sommets du polygone ROI dans le repère global.
        
        Args:
            roi_item : pg.RectROI ou pg.PolyLineROI
        
        Returns:
            liste de tuples (x, y)
        """
        if isinstance(roi_item, pg.RectROI):
            x, y = roi_item.pos()
            rw, rh = roi_item.size()
            alpha = roi_item.angle() * np.pi / 180
            
            # Matrice de rotation
            R = np.array([
                [np.cos(alpha), -np.sin(alpha)],
                [np.sin(alpha),  np.cos(alpha)]
            ])
            
            # Sommets locaux du rectangle
            coins_locaux = np.array([[0, 0], [rw, 0], [rw, rh], [0, rh]])
            
            # Rotation + translation
            return [R @ c + np.array([x, y]) for c in coins_locaux]
        
        elif isinstance(roi_item, pg.PolyLineROI):
            pos = roi_item.pos()
            return [(pos.x() + h.pos().x(), pos.y() + h.pos().y()) 
                    for h in roi_item.getHandles()]
        
        else:
            raise TypeError(f"Type de ROI non supporté : {type(roi_item)}")
    
    def get_grid_size(self, roi_item):
        """
        Retourne (nbx, nby) — taille réelle de la grille (sans plafond).
        
        Args:
            roi_item : pg.RectROI ou pg.PolyLineROI
        
        Returns:
            tuple (nbx, nby) — nombre de points en X et Y
        """
        if isinstance(roi_item, pg.RectROI):
            rw, rh = roi_item.size()
            nbx = round(rw / self.step) + 1
            nby = round(rh / self.step) + 1
        
        elif isinstance(roi_item, pg.PolyLineROI):
            coins = self.get_roi_corners(roi_item)
            polygone = Polygon(coins)
            minx, miny, maxx, maxy = polygone.bounds
            nbx = round((maxx - minx) / self.step) + 1
            nby = round((maxy - miny) / self.step) + 1
        
        else:
            nbx, nby = 0, 0
        
        return nbx, nby
    
    # ========================================================================
    #  RECUPERATION DES POINTS DANS LA ROI
    # ========================================================================
    def get_points_in_roi(self, roi_item, angle=0):
        """
        Retourne liste des points du maillage virtuel dans la ROI.
        Parcours en serpentin pour optimiser le scan.
        
        Args:
            roi_item : pg.RectROI ou pg.PolyLineROI
            angle : float, angle de rotation en degrés
        
        Returns:
            liste de tuples (x, y) — coordonnées physiques
        """
        coins = self.get_roi_corners(roi_item)
        polygone = Polygon(coins)
        minx, miny, maxx, maxy = polygone.bounds
        
        if angle != 0.0:
            # ===== GRILLE TOURNÉE =====
            cx = (minx + maxx) / 2
            cy = (miny + maxy) / 2
            alpha = np.radians(angle)
            cos_a, sin_a = np.cos(alpha), np.sin(alpha)
            
            diag = np.sqrt((maxx - minx)**2 + (maxy - miny)**2) / 2
            xs = np.arange(cx - diag, cx + diag + self.step, self.step)
            ys = np.arange(cy - diag, cy + diag + self.step, self.step)
            
            # Créer la grille
            xx, yy = np.meshgrid(xs, ys)
            
            grid_points = np.column_stack([xx.flatten(), yy.flatten()])
            
            # TRANSLATION pour que le centre soit à l'origine
            grid_points_translated = grid_points - np.array([cx, cy])
            
            # Matrice de rotation
            rotation_matrix = np.array([[cos_a, -sin_a], [sin_a, cos_a]])
            
            # ROTATION
            rotated_points = grid_points_translated @ rotation_matrix.T
            
            # Translation
            rotated_points = rotated_points + np.array([cx, cy])
            
            # Itérer directement sur les points après rotation
            points = []
            for px, py in rotated_points:
                if polygone.contains(Point(px, py)) or polygone.boundary.contains(Point(px,py)):
                    points.append((px, py))
            
            print(f"{config.MSG_INFO} Points + rotation : {len(points)}")
            
        else:
            # ===== GRILLE STANDARD SANS ROTATION =====
            xs = np.arange(np.floor(minx), np.ceil(maxx) + self.step, self.step)
            ys = np.arange(np.floor(miny), np.ceil(maxy) + self.step, self.step)
            
            points = []
            for i, py in enumerate(ys):
                ligne = [px for px in xs if polygone.contains(Point(px, py)) or polygone.boundary.contains(Point(px,py))]
                if i % 2 == 1:
                    ligne = ligne[::-1]
                points.extend([(px, py) for px in ligne])
            min_px = min(point[0] for point in points)
            min_py = min(point[1] for point in points)
            max_px = max(point[0] for point in points)
            max_py = max(point[1] for point in points)
            
            
        
        print(f"{config.MSG_INFO} Points dans la ROI : {len(points)}")
        return points
    # ========================================================================
    #  GENERATION D'UNE LISTE DE POINTS CORRESPONDANT A UN ALLER-RETOUR
    # ========================================================================
    
    @staticmethod
    def make_aller_retour(points):
        """
        Mode aller-retour (AR) : duplique la liste en miroir.
        
        Utile pour les scans où on veut revenir au point de départ.
        Aller  : points[0] → points[N-1]
        Retour : points[N-1] → points[0]
        
        Args:
            points : liste de tuples (x, y)
        
        Returns:
            points + reversed(points) — 2*N points
        """
        ar = points + points[::-1]
        print(f"{config.MSG_INFO} Aller-retour : {len(points)} unique → {len(ar)} total")
        return ar
    
    # ========================================================================
    #  VALEURS DIGITALES POUR AFFICHAGE CRIO/MPA3
    # ========================================================================
    
    @staticmethod
    def points_to_grid(points, step):
        """
        Recalcule les indices de grille (ldx, ldy) depuis les coordonnées.
        
        Args:
            points : liste de tuples (x, y)
            step : taille du pas (µm)
        
        Returns:
            tuple (ldx, ldy) — listes d'indices entiers
        """
        if not points:
            return [], []
        
        pts = np.array(points)
        x0 = pts[:, 0].min()
        y0 = pts[:, 1].min()
        
        ldx = np.round((pts[:, 0] - x0) / step).astype(int).tolist()
        ldy = np.round((pts[:, 1] - y0) / step).astype(int).tolist()
        
        return ldx, ldy
    
    # ========================================================================
    #  DÉCOUPE EN SOUS-ROI POUR IMAGE DE TAILLE <max_size (ie. 256x256)
    # ========================================================================
        
    def split_into_subrois(self, points, max_size=config.MAX_GRID_SIZE, overlap_steps=0):
        if not points:
            return []
    
        pts = np.array(points)
        x0 = pts[:, 0].min()
        y0 = pts[:, 1].min()
    
        idx_x = np.round((pts[:, 0] - x0) / self.step).astype(int)
        idx_y = np.round((pts[:, 1] - y0) / self.step).astype(int)
    
        max_ix = idx_x.max()
        max_iy = idx_y.max()
    
        #pas de décalage des sous rois
        stride = max_size - overlap_steps
    
        def compute_starts(max_idx):
            
            """Blocs de max_size espacés de stride, + 1 bloc ancré sur le bord droit."""
            starts = list(range(0, max_idx, stride))
            # Bloc supplémentaire ancré sur le bord droit
            n_blocs=len(starts)
            starts.append(stride*n_blocs)
            
            return sorted(set(starts))
    
        x_starts = compute_starts(max_ix)
        y_starts = compute_starts(max_iy)
    
        n_x = len(x_starts)
        n_y = len(y_starts)
        print(f"{config.MSG_INFO} Pavage : {n_x}×{n_y} blocs, Pas={stride} px, overlap={overlap_steps}")
    
        result = []
    
        for by_idx, by in enumerate(y_starts):
            for bx_idx, bx in enumerate(x_starts):
    
                bx_end = bx + max_size - 1
                by_end = by + max_size - 1
    
                mask = (
                    (idx_x >= bx) & (idx_x <= bx_end) &
                    (idx_y >= by) & (idx_y <= by_end)
                )
    
                bloc = [points[i] for i in np.where(mask)[0]]
    
                if not bloc:
                    continue
    
                print(f"{config.MSG_INFO} Bloc ({bx_idx},{by_idx}) : "
                      f"x=[{bx},{bx_end}] y=[{by},{by_end}] "
                      f"→ {len(bloc)} points")
                result.append(bloc)
    
        print(f"{config.MSG_INFO} Découpe terminée : {len(result)} sous-ROI(s)")
        return result
    
   
    # ========================================================================
    #  IMPORT/EXPORT FICHIERS
    # ========================================================================
    
    def load_roi_file(self, path):
        """
        Charge un fichier ROI (.txt) + métadonnées associées si disponibles.

        Returns:
            dict avec données scan + roi_definition (si dispo)
        """
        with open(path, "r", encoding="utf-8") as f:
            lignes = f.readlines()

        if len(lignes) < 2:
            return None

        # --- paramètres ---
        vals = lignes[1].strip().split()
        if len(vals) < 6:
            return None

        px, py, w_r, h_r, angle, step = [float(v) for v in vals[:6]]
        xPE = float(vals[6]) if len(vals) > 6 else 0.0
        yPE = float(vals[7]) if len(vals) > 7 else 0.0
        zPE = float(vals[8]) if len(vals) > 8 else 0.0

        # --- points ---
        points, ldx, ldy = [], [], []
        for ligne in lignes[2:]:
            v = ligne.strip().split()
            if len(v) >= 4:
                points.append((float(v[0]), float(v[1])))
                ldx.append(int(float(v[2])))
                ldy.append(int(float(v[3])))

        # --- metadata JSON ---
        metadata_path = path.replace(".txt", "_metadata.json")
        metadata = None
        roi_definition = None

        if os.path.exists(metadata_path):
            try:
                with open(metadata_path, "r", encoding="utf-8") as f:
                    metadata = json.load(f)

                roi_definition = metadata.get("roi_definition", None)

            except Exception as e:
                print(f"{config.MSG_WARNING} Erreur lecture metadata: {e}")

        # --- fallback si pas de roi_definition ---
        if roi_definition is None:
            roi_definition = {
                "type": "Rectangle",
                "pos": [px, py],
                "size": [w_r, h_r],
                "angle": angle,
                "points": None
            }

        return {
            'name': os.path.basename(path),
            'path': path,

            # scan
            'points': points,
            'ldx': ldx,
            'ldy': ldy,

            # géométrie
            'px': px, 'py': py,
            'w': w_r, 'h': h_r,
            'angle': angle,
            'step': step,

            # stage
            'xPE': xPE, 'yPE': yPE, 'zPE': zPE,

            # metadata enrichie
            'metadata': metadata,
            'roi_definition': roi_definition
        }
    
    def import_roi_files(self, file_paths):
        """
        Importe plusieurs fichiers ROI dans la liste.
        
        Args:
            file_paths : liste de chemins
        """
        for path in file_paths:
            try:
                d = self.load_roi_file(path)
                if d:
                    self.roi_data_list.append(d)
                    print(f"{config.MSG_SUCCESS} Importé : {d['name']}  ({len(d['points'])} points)")
            except Exception as e:
                print(f"{config.MSG_ERROR} Erreur import {path} : {e}")
    
    def import_roi_from_json(self, json_path):
        """
        Importe un ROI parent et toutes ses sous-ROI à partir du fichier JSON.
        Les sous-ROI récupèrent le tracé (roi_definition) du parent.
        """
        if not os.path.exists(json_path):
            print(f"{config.MSG_ERROR} JSON non trouvé : {json_path}")
            return []  # ✅ Retourner liste vide au lieu de None
        
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
        except Exception as e:
            print(f"{config.MSG_ERROR} Impossible de lire JSON {json_path} : {e}")
            return []
        
        roi_def = meta.get("roi_definition", None)
        if roi_def is None:
            print(f"{config.MSG_ERROR} Pas de roi_definition dans {json_path}")
            return []
        
        # Parcourir tous les fichiers listés dans data_files
        sub_paths = []
        
        for file_rel in meta.get("files", {}).get("data_files", []):
            
            # 🔥 Nettoyer le chemin relatif
            file_rel_clean = file_rel.replace("rois\\", "").replace("rois/", "")
            file_path = os.path.join(os.path.dirname(json_path), file_rel_clean)
            file_path = os.path.normpath(file_path)
            
            d = self.load_roi_file(file_path)
            if d is None:
                print(f"{config.MSG_ERROR} Fichier invalide : {file_path}")
                continue
            
            # ✅ CORRECTION: Garder les points du fichier .txt
            # Les points du fichier sont les VRAIS points de scan
            # Ne pas les remplacer par les sommets du polygone
            
            # Ajouter roi_definition du parent pour la géométrie
            d["roi_definition"] = roi_def
            
            # ✅ Stocker aussi les métadonnées du parent
            d["parent_metadata"] = meta
            d["num_subrois"] = meta.get("num_subrois", 1)
            
            self.roi_data_list.append(d)
            sub_paths.append(file_path)
            
            print(f"{config.MSG_SUCCESS} Importé : {d['name']} ({len(d['points'])} points)")
        
        return sub_paths

    def save_roi(self, roi_item, output_path, roi_name="ROI_001", angle=0.0, 
             overlap_um=0.0, dwell_us=None, time_per_point_ms=None, notes="", 
             stage_X=0, stage_Y=0, stage_Z=0):

        
        # --- Fonctions utilitaires de rotation ---
        def rotate_points(points, angle_deg):
            theta = np.deg2rad(angle_deg)
            R = np.array([[np.cos(theta), -np.sin(theta)],
                        [np.sin(theta),  np.cos(theta)]])
            return [(R @ np.array([x, y])).tolist() for x, y in points]

        def rotate_points_inverse(points, angle_deg):
            return rotate_points(points, -angle_deg)

        #Retour si pas de roi sélectionnée
        if roi_item == None:
            print(f"{config.MSG_WARNING} Aucune roi active!")
            return

        # --- 1. Récupérer les points dans le repère affiché ---
        points_world = self.get_points_in_roi(roi_item, angle)

        # Détecter le type de ROI
        is_rect = isinstance(roi_item, pg.RectROI)

        # --- 2. Transformer les points pour calcul de la grille ---
        if is_rect:
            points_grid = rotate_points_inverse(points_world, angle)  # repère grille aligné
        else:
            points_grid = points_world  # PolyLineROI déjà aligné angle=0

        # --- 3. Taille de la bounding box ---
        nbx, nby = self.get_grid_size(roi_item)

        # --- 4. Calcul overlap en pas ---
        overlap_steps = int(round(overlap_um / self.step)) if overlap_um > 0 else 0
        print(f"{config.MSG_INFO} Overlap : {overlap_um} µm = {overlap_steps} steps")

        # --- 5. Fonction d’écriture de fichier texte ---
        def write_file(fname, pts_world, ldx, ldy):
            if not pts_world:
                return
            arr = np.array(pts_world)
            if arr.shape[1] == 4:
                ldx = arr[:, 2].astype(int)
                ldy = arr[:, 3].astype(int)
                pts_xy = arr[:, :2]
                px_min, py_min = pts_xy[:, 0].min(), pts_xy[:, 1].min()
                px_max, py_max = pts_xy[:, 0].max(), pts_xy[:, 1].max()
            else:
                pts_xy = arr
                px_min, py_min = arr[:, 0].min(), arr[:, 1].min()
                px_max, py_max = arr[:, 0].max(), arr[:, 1].max()
            width = px_max - px_min
            height = py_max - py_min
            with open(fname, "w") as F:
                F.write("ROI_X\tROI_y\tWidth (um)\tHeight (um)\tAngle (deg)\tPixel size (um)\txPe\tyPe\tzPe\n")
                F.write(f"{px_min}\t{py_min}\t{width}\t{height}\t{angle}\t{self.step}\t{stage_X}\t{stage_Y}\t{stage_Z}\n")
                for c, (px, py) in enumerate(pts_world):
                    F.write(f"{px}\t{py}\t{ldx[c]}\t{ldy[c]}\n")

        saved_files = []

        # --- 6. ROI simple (petite taille) ---
        if nbx <= config.MAX_GRID_SIZE and nby <= config.MAX_GRID_SIZE:
            points_xy = [(p[0], p[1]) for p in points_world]  # repère réel
            ldx_list, ldy_list = self.points_to_grid(points_grid, self.step)  # repère grille
            points_ar = self.make_aller_retour(points_xy)
            ldx_ar = ldx_list + ldx_list[::-1]
            ldy_ar = ldy_list + ldy_list[::-1]

            fname = output_path + ".txt"
            write_file(fname, points_ar, ldx_ar, ldy_ar)
            saved_files.append(fname)
            print(f"{config.MSG_SUCCESS} Sauvegarde : {len(points_ar)} points → {fname}")

        # --- 7. ROI complexe (split en sous-ROI) ---
        else:
            subrois_grid = self.split_into_subrois(points_grid, overlap_steps=overlap_steps)
            for i, sub_grid in enumerate(subrois_grid):
                # Indices dans repère grille
                sub_ldx, sub_ldy = self.points_to_grid(sub_grid, self.step)

                # Reprojection vers repère réel
                if is_rect:
                    sub_world = rotate_points(sub_grid, angle)
                else:
                    sub_world = sub_grid

                sub_ar = self.make_aller_retour(sub_world)
                sub_ldx_ar = sub_ldx + sub_ldx[::-1]
                sub_ldy_ar = sub_ldy + sub_ldy[::-1]

                fname = f"{output_path}_sub{i+1:02d}.txt"
                write_file(fname, sub_ar, sub_ldx_ar, sub_ldy_ar)
                saved_files.append(fname)

            print(f"{config.MSG_SUCCESS} Sauvegarde {len(subrois_grid)} sous-ROI(s)")

        # --- 8. Métadonnées ---
        """ dimensions = {
            "width": float(np.array(points_world)[:, 0].max() - np.array(points_world)[:, 0].min()),
            "height": float(np.array(points_world)[:, 1].max() - np.array(points_world)[:, 1].min())
        } """

        roi_type = "Rectangle" if is_rect else "Polygone"

        roi_def = {
            "type": roi_type,
            "angle": float(angle)
        }

        if isinstance(roi_item, pg.RectROI):
            pos = roi_item.pos()
            size = roi_item.size()

            roi_def.update({
                "pos": [float(pos.x()), float(pos.y())],
                #"size": [float(size.x()), float(size.y())],
                "points": None
            })

        elif isinstance(roi_item, pg.PolyLineROI):
            pts = [(float(h.pos().x()), float(h.pos().y())) for h in roi_item.getHandles()]
            roi_def.update({
                "points": pts,
                "pos": None,
                "size": None,
                "closed": True
            })

        # --- sauvegarde état complet ---
        try:
            roi_def["state"] = roi_item.saveState()
            
        except Exception as e:
            print(f"{config.MSG_WARNING} Impossible de sauvegarder state ROI: {e}")
            roi_def["state"] = None


        # --- METADATA ---
        metadata = {
            "roi_name": roi_name,
            "roi_type": roi_type,
            "created": datetime.now().isoformat(),

            "points_count": len(points_world),
            "total_points_with_aller_retour": len(points_ar) if 'points_ar' in locals() else len(points_world) * 2,

            "geometry": {
                "rotation_angle": float(angle),
                "step_size_um": float(self.step),
                "grid_size": {"nbx": int(nbx), "nby": int(nby)}
            },

            # définition ROI
            "roi_definition": roi_def,

            "scan_parameters": {
                "overlap_um": float(overlap_um),
                "overlap_steps": int(overlap_steps),
                "dwell_us": dwell_us,
                "time_per_point_ms": time_per_point_ms,
                "is_complex_roi": nbx > config.MAX_GRID_SIZE or nby > config.MAX_GRID_SIZE,
                "num_subrois": len(subrois_grid) if 'subrois_grid' in locals() else 1,
                "Stage position X": stage_X,
                "Stage position Y": stage_Y,
                "Stage position Z": stage_Z
            },

            "files": {
                "data_files": saved_files,
                "metadata_file": output_path + "_metadata.json",
                "Brightfield_image": output_path + ".jpg",
                "MPA3": ""
            },

            "notes": notes
        }

        # --- 9. Sauvegarde JSON ---
        metadata_path = output_path + "_metadata.json"
        try:
            with open(metadata_path, "w", encoding='utf-8') as f:
                json.dump(metadata, f, indent=2, ensure_ascii=False)
            print(f"{config.MSG_SUCCESS} Métadonnées sauvegardées: {metadata_path}")
        except Exception as e:
            print(f"{config.MSG_ERROR} Erreur sauvegarde métadonnées: {e}")
            metadata_path = None

        return {
            'txt_files': saved_files,
            'metadata_file': metadata_path,
            'metadata': metadata
        }
    
    
    # ========================================================================
    #  GESTION LISTE
    # ========================================================================
    
    def get_roi_count(self):
        """Retourne le nombre de ROI importées."""
        return len(self.roi_data_list)
    
    def get_roi_by_index(self, index):
        """Retourne une ROI par index."""
        if 0 <= index < len(self.roi_data_list):
            return self.roi_data_list[index]
        return None
    
    def delete_roi(self, index):
        """Supprime une ROI par index."""
        if 0 <= index < len(self.roi_data_list):
            self.roi_data_list.pop(index)
    
    def clear_all(self):
        """Efface toutes les ROI."""
        self.roi_data_list.clear()

    def select_roi(self, index):
            """
            Sélectionne une ROI par son index dans la liste.
            
            Args:
                index : int, index de la ROI dans roi_data_list
            
            Returns:
                dict : la ROI sélectionnée, ou None si index invalide
            """
            if 0 <= index < len(self.roi_data_list):
                self.selected_roi = self.roi_data_list[index]
                print(f"{config.MSG_INFO} ROI sélectionnée : {self.selected_roi['name']}")
                return self.selected_roi
            else:
                print(f"{config.MSG_ERROR} Index ROI invalide : {index}")
                return None
    
    def get_selected_roi(self):
        """Retourne la ROI sélectionnée."""
        return self.selected_roi
