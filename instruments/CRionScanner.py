# -*- coding: utf-8 -*-

import socket
import numpy as np
import config

class CRionScanner:

    def __init__(self):
        self.clientEmission = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.clientReception = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.cX = config.CRIO_CALIB_X
        self.cY = config.CRIO_CALIB_Y
        self.E  = config.CRIO_ENERGY_MEV
        self.Xa = np.array([],dtype='>i2')   #arrays of analog positions for custom scan
        self.Ya = np.array([],dtype='>i2')
        self.Xd = np.array([],dtype=np.ubyte)    #arrays of digital positions for custom scan
        self.Yd = np.array([],dtype=np.ubyte)
        self.PointParameters = np.array([],dtype='>u2') #arrays of parameters for each point
        self.list_of_points=[] # contains the list of scanning points. It is a list of 2 lists : (x, y) and parameters
        
    def connect(self, ip, port1, port2):
        self.clientEmission.settimeout(config.CRIO_TIMEOUT)
        self.clientReception.settimeout(config.CRIO_TIMEOUT)
        self.clientEmission.connect((ip, port1))
        self.clientReception.connect((ip, port2))

    def disconnect(self):
        self.clientEmission.close()
        self.clientReception.close()

    def send(self, command, encode = True):
        if encode:
            self.clientEmission.sendall(command.encode())
        else:
            self.clientEmission.sendall(command)
    
    def getStatus(self):
        self.send("000018GET SCANNER STATUS")
        msg=""
        cnt=0
        while(msg.find('SCANNER STATUS') == -1 and cnt < 10000):
            taille = int(self.clientReception.recv(6))
            msg = self.clientReception.recv(taille).decode()
            cnt+=1
        
        if cnt==9999:
            msg="No status received"
        
        return msg


    def setEnergy(self, e):
        self.E=e

    def getEnergy(self):
        return self.E

    def getCalX(self):
        return self.cX

    def getCalY(self):
        return self.cY

    def start(self):
        self.send("000010START SCAN")

    def setNbScan(self,nb):
        l=len('SET NbrSCAN = ')+len(str(nb))
        command = str(l).zfill(6) + 'SET NbrSCAN = ' + str(nb)
        self.send(command)

    def setScanSpeed(self, value):
        msg = "SET SCAN SPEED = " + str(value)
        command = str(len(msg)).zfill(6) + msg
        self.send(command)
        print("DEBUG: ",command)
        
    def setScanSpeedUnit(self, unit):
        #unit = "µs" or "ms"
        command = "000019SET VarSpeedUnit " + unit
        print(command.encode())
        #self.send(command)
    
    def setWait(self):
        self.send("000008SET WAIT")
    
    def setNoWait(self):
        self.send("000011SET NO WAIT")
    
    def setCounter(self, n):
        self.send("000023SET EXTTRIG COUNTER = " + str(n))
        
    def stop(self):
        #print("CRionScanner stop")
        self.send('000009STOP SCAN')

    def displayMsg(self):
        print(self.clientReception.recv(1024).decode())

    def resetScanData(self):
        self.Xa = np.array([],dtype='>i2')   #arrays of analog positions for custom scan
        self.Ya = np.array([],dtype='>i2')   
        self.Xd = np.array([],dtype=np.ubyte)    #arrays of digital positions for custom scan
        self.Yd = np.array([],dtype=np.ubyte)    
        self.PointParameters = np.array([],dtype='>u2') #arrays of parameters for each point

    def addPointAnalog(self, Xa, Ya):
        x = np.array([Xa], dtype='>i2')
        y = np.array([Ya], dtype='>i2')
        self.Xa = np.concatenate((self.Xa, x))
        self.Ya = np.concatenate((self.Ya ,y))

    def addPointDigital(self, Xd, Yd):
        x = np.array([Xd], dtype=np.ubyte)
        y = np.array([Yd], dtype=np.ubyte)
        self.Xd = np.concatenate((self.Xd, x))
        self.Yd = np.concatenate((self.Yd ,y))

    def addParameterConstantTime(self):
        self.PointParameters = np.concatenate((self.PointParameters, np.array([0], dtype='>u2')))
        
    def addParameter(self, value, nb_ions=True):
        if value > 16383:
            value = 16383
        data = np.array([value], dtype='>u2')
        
        if nb_ions==True:
            data[0] = data[0] | 16384 # turn bit 14 to 1
        else:
            data[0] = data[0] & 16383 # turn bit 14 to 0. 16383 = 0b0011 1111 1111 1111 
            
        # print("value : ", data[0])
        self.PointParameters = np.concatenate((self.PointParameters, data))

    def sendScanData(self):
        datalength = len(self.Xa)*8

        length = len("SCAN DATA = ") + len(str(datalength))
        msg = str(length).zfill(6) + "SCAN DATA = " + str(datalength)
        msg_list = []
        for c in msg:
            msg_list.append(ord(c)) 

        for i in range(len(self.Xa)):
            msg_list.append(np.uint8(self.Xa[i] >> 8 & 0xFF))
            msg_list.append(self.Xa[i] & 0xFF)
            msg_list.append(self.Ya[i] >> 8 & 0xFF)
            msg_list.append(self.Ya[i] & 0xFF)

        for i in range(len(self.Xd)):
            msg_list.append(255-self.Xd[i])
            msg_list.append(255-self.Yd[i])
            msg_list.append(self.PointParameters[i] >> 8 & 0xFF)
            msg_list.append(self.PointParameters[i] & 0xFF)

        msg_list[-2] = msg_list[-2] | 128 #switch bit 7 to 1 for the last point
        
        command = bytes(msg_list)
        
        self.send(command, encode=False)


    def calculateScanPoints(self, nbPtsX = 128, nbPtsY = 128, sizeX = 100, sizeY = 100, offsetX = 0, offsetY = 0):
        X_um = np.linspace(-sizeX/2, sizeX/2, nbPtsX)+offsetX
        Y_um = np.linspace(-sizeY/2, sizeY/2, nbPtsY)+offsetY
        X_digit = np.array(np.linspace(0, nbPtsX-1, nbPtsX), dtype=np.ubyte)
        Y_digit = np.array(np.linspace(0, nbPtsY-1, nbPtsY), dtype=np.ubyte)
        X_analog = np.array(X_um*self.E*self.cX, dtype='>i2')
        Y_analog = np.array(Y_um*self.E*self.cY, dtype='>i2')
        print("DEBUG: Analog calc")
        self.resetScanData()

        for y in Y_analog:
            for x in X_analog:
                self.addPointAnalog(x, y)
            X_analog = X_analog[::-1]

        for y in Y_analog[::-1]:
            for x in X_analog:
                self.addPointAnalog(x, y)
            X_analog = X_analog[::-1]

        for y in Y_digit:
            for x in X_digit:        
                self.addPointDigital(x, y)
                self.addParameterConstantTime()
            X_digit = X_digit[::-1]

        for y in Y_digit[::-1]:
            for x in X_digit:        
                self.addPointDigital(x, y)
                self.addParameterConstantTime()
            X_digit = X_digit[::-1]

        self.sendScanData()

        
