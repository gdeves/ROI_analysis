# -*- coding: utf-8 -*-
from time import sleep
import config
from epics import Motor


class XYZStage:

    def __init__(self):
        self.mx = Motor(config.STAGE_PREFIX + config.STAGE_MOTOR_X)
        self.my = Motor(config.STAGE_PREFIX + config.STAGE_MOTOR_Y)
        self.mz = Motor(config.STAGE_PREFIX + config.STAGE_MOTOR_Z)

    def getXYZ(self):
        X = self.mx.RBV
        Y = self.my.RBV
        Z = self.mz.RBV
        return (X, Y, Z)

    def moveAXYZ(self, x, y, z):
        self.mx.move(x)
        self.my.move(y)
        self.mz.move(z)
        sleep(.1)
        while (self.mx.DMOV == 0) or (self.my.DMOV == 0) or (self.mz.DMOV == 0):
            sleep(.1)
            #pass
        return
