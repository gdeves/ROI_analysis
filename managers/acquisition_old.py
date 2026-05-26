# -*- coding: utf-8 -*-
"""
Created on Mon Jul 17 17:22:59 2017

@author: Admin
"""

#from threading import Thread, Timer
from threading import Thread
import time
from instruments.XYZ import XYZStage
from instruments.CRionScanner import CRionScanner

class Acquisition():
    def __init__(self, liste, acq_ip, acq_port1, acq_port2):
        #Thread.__init__(self)
        self.scanner = CRionScanner()
        self.scanner.connect(acq_ip, acq_port1, acq_port2)
        self.liste = liste
        self.isRunning = False
        self.stage = XYZStage()
        self.IgnoreScanData=False
        self.IgnoreNbScan=False
        self.timer=None

    def __del__(self):
        self.scanner.disconnect()
        del self.scanner

    def setIgnoreScanData(self, b):
        self.IgnoreScanData=b

    def set_list(self, liste):
        self.liste = liste

    def run(self):
        for l in self.liste:
            if self.isRunning:
                x=l[0]
                y=l[1]
                z=l[2]
                t=l[3]
                dwtime=l[4]
                #dwtime=2124 #IPHC !
                print(f'[{time.strftime("%H:%M:%S")}]  :  moving stage...')
                self.stage.moveAXYZ(x,y,z)
                gx, gy, gz = self.stage.getXYZ()
                print(f'[{time.strftime("%H:%M:%S")}]  :  x={str(gx)}  -  y={str(gy)}  -  z={str(gz)}')
                if self.IgnoreScanData is False:
                    print(f'[{time.strftime("%H:%M:%S")}]  :  sending scan points to CRIO')
                    w=int(l[5])
                    h=int(l[6])
                    rx=int(l[7])
                    ry=int(l[8])
                    self.scanner.calculateScanPoints(rx,ry,w,h)
                    self.scanner.sendScanData()
                    print(f'[{time.strftime("%H:%M:%S")}]  :  scan points sent to CRIO')

                print(f'[{time.strftime("%H:%M:%S")}]  :  start scan')
#                if self.IgnoreNbScan==False:
#                    if self.IgnoreScanData==False:
#                        self.scanner.setNbScan(str(int(float(n)/2.)))
#                    else:
#                        self.scanner.setNbScan(str(n))
                self.scanner.setScanSpeed(int(dwtime))
                self.scanner.setNbScan(str(-1))
                self.scanner.start()
                t0=time.time()
                while "End of scan" not in self.scanner.clientReception.recv(1024).decode():
                    time.sleep(0.05)
                    if int(time.time() - t0) > int(t):
                        self.scanner.stop()
                print(f'[{time.strftime("%H:%M:%S")}]  :  end of scan')

        print(f'[{time.strftime("%H:%M:%S")}]  :  end of auto acquisition')
        self.scanner.stop()
        self.isRunning = False

    def start(self):
        self.isRunning = True
        self.t = Thread(target = self.run)
        self.t.start()

    def stop(self):
        self.isRunning = False
        #self.timer.cancel()
        self.scanner.stop()

    def getXYZ(self):
        return self.stage.getXYZ()

    def temp(self):
        self.scanner.calculateScanPoints()
