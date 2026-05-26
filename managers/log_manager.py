import os
from datetime import datetime
import config

def create_log_file(base_dir="logs"):
    os.makedirs(base_dir, exist_ok=True)

    date_str = datetime.now().strftime("%Y%m%d")

    i = 1
    while True:
        filename = f"log_{date_str}_serie_{i:03d}.txt"
        path = os.path.join(base_dir, filename)
        if not os.path.exists(path):
            return path
        i += 1


class RunLogger:

    def __init__(self, base_dir="logs"):
        self.path = create_log_file(base_dir)
        self.f = open(self.path, "w", encoding="utf-8")
        self.global_start = datetime.now()

        self.f.write("=== RUN START ===\n")
        self.f.write(f"Start global: {self.global_start.replace(microsecond=0).isoformat()}\n\n")

    def log_roi_start(self, name, real_tpp):
        self.roi_start = datetime.now()
        self.f.write(f"--- ROI: {name} ---\n")
        self.f.write(f"Start: {self.roi_start.replace(microsecond=0).isoformat()}\n")
        self.f.write(f"--- Real time per point (ms): {real_tpp} ---\n")

    def log_roi_end(self, status="OK", error=None):
        roi_end = datetime.now()
        duration = roi_end - self.roi_start

        if error:
            self.f.write(f"Error: {error}\n")

        self.f.write(f"End: {roi_end.replace(microsecond=0).isoformat()}\n")
        self.f.write(f"Duration: {duration}\n")
        self.f.write(f"Status: {status}\n\n")

    def close(self):
        global_end = datetime.now()
        self.f.write("=== RUN END ===\n")
        self.f.write(f"End global: {global_end.replace(microsecond=0).isoformat()}\n")
        self.f.write(f"Total duration: {global_end - self.global_start}\n")
        self.f.close()

        print(f"{config.MSG_SUCCESS} Log créé : {self.path}")