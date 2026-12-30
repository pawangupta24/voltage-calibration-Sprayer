"""Minimal OWON SPE-series SCPI driver (115200 8N1), the subset run_cal.py uses."""
import time

import serial


class OwonPSU:
    def __init__(self, port):
        self.s = serial.Serial()
        self.s.port, self.s.baudrate, self.s.timeout = port, 115200, 1
        self.s.dtr = False
        self.s.rts = False
        self.s.open()

    def query(self, cmd):
        self.s.reset_input_buffer()
        self.s.write((cmd + "\n").encode())
        return self.s.readline().decode(errors="replace").strip()

    def write(self, cmd):
        self.s.write((cmd + "\n").encode())
        time.sleep(0.1)

    def idn(self):
        return self.query("*IDN?")

    def output(self, on):
        self.write("OUTP ON" if on else "OUTP OFF")

    def set_voltage(self, v):
        self.write(f"VOLT {v:.3f}")

    def measure(self):
        v, i = self.query("MEAS:ALL?").split(",")[:2]
        return float(v), float(i)

    def local(self):
        self.write("SYST:LOC")

    def close(self):
        self.s.close()
