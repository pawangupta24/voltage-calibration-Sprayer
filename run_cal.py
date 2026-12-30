#!/usr/bin/env python3
"""Step the OWON PSU through calibration voltages and log ESP32/ADS1115 readings.

For each setpoint: set voltage, discard SETTLE_S of data, then record RECORD_S.
Each ESP32 line "A<n>  counts ... Vadc ... " becomes one CSV row tagged with the
setpoint and the PSU's measured V/I (polled once per ESP32 print pass).
"""
import csv
import os
import re
import sys
import time

import serial

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # owon_psu.py lives beside this script
sys.path.insert(1, os.path.expanduser("~"))
from owon_psu import OwonPSU  # noqa: E402

VOLTAGES = [5.04, 5.1, 6.04, 6.1, 7.04, 7.1, 8.04, 8.1, 9.04, 9.1, 10.04, 10.1,
            11.04, 11.1, 12.04, 12.1, 13.04, 13.1, 14.04, 14.1, 15.04, 15.1]
RECORD_S = 180
SETTLE_S = 10
ESP_PORT = "COM4"    # was /dev/ttyUSB0 (Linux)
PSU_PORT = "COM12"   # was /dev/ttyUSB1
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

LINE_RE = re.compile(r"^A(\d)\s+counts\s+(-?[\d.]+)\s+Vadc\s+(-?[\d.]+)\s+V")
TEMP_RE = re.compile(r"temp\s+(-?[\d.]+)\s+C")


def open_esp():
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = ESP_PORT, 115200, 1
    s.dtr = False  # don't reset the ESP32 on open
    s.rts = False
    s.open()
    return s


def main():
    stamp = time.strftime("%Y%m%d_%H%M%S")
    all_path = os.path.join(OUT_DIR, f"cal_all_{stamp}.csv")
    raw_path = os.path.join(OUT_DIR, f"cal_raw_{stamp}.log")
    psu = OwonPSU(PSU_PORT)
    esp = open_esp()
    print(psu.idn(), flush=True)
    v_start = float(psu.query("VOLT?"))
    if psu.query("OUTP?").upper() not in ("ON", "1"):
        psu.output(True)

    fields = ["t_unix", "t_in_step_s", "v_set", "psu_v", "psu_i",
              "channel", "counts", "vadc", "temp_c", "raw"]
    with open(all_path, "w", newline="") as fa, open(raw_path, "w") as fr:
        wa = csv.DictWriter(fa, fieldnames=fields)
        wa.writeheader()
        for idx, v in enumerate(VOLTAGES, 1):
            psu.set_voltage(v)
            print(f"[{idx}/{len(VOLTAGES)}] {time.strftime('%H:%M:%S')} set {v:.2f} V, settling {SETTLE_S}s", flush=True)
            t_end_settle = time.time() + SETTLE_S
            while time.time() < t_end_settle:
                esp.readline()
            esp.reset_input_buffer()

            step_path = os.path.join(OUT_DIR, f"cal_{v:05.2f}V_{stamp}.csv")
            psu_v, psu_i = psu.measure()[:2]
            t0 = time.time()
            n = 0
            with open(step_path, "w", newline="") as fs:
                ws = csv.DictWriter(fs, fieldnames=fields)
                ws.writeheader()
                while time.time() - t0 < RECORD_S:
                    line = esp.readline().decode(errors="replace").strip()
                    if not line:
                        continue
                    now = time.time()
                    fr.write(f"{now:.3f}\t{v}\t{line}\n")
                    m = LINE_RE.match(line)
                    if not m:
                        continue
                    ch = int(m.group(1))
                    if ch == 1:  # new print pass -> refresh PSU reading
                        psu_v, psu_i = psu.measure()[:2]
                    t = TEMP_RE.search(line)
                    row = dict(t_unix=f"{now:.3f}", t_in_step_s=f"{now - t0:.2f}",
                               v_set=v, psu_v=psu_v, psu_i=psu_i, channel=ch,
                               counts=m.group(2), vadc=m.group(3),
                               temp_c=t.group(1) if t else "", raw=line)
                    ws.writerow(row)
                    wa.writerow(row)
                    n += 1
            fa.flush(); fr.flush()
            print(f"    done: {n} rows, PSU {psu_v:.3f} V {psu_i:.3f} A -> {os.path.basename(step_path)}", flush=True)

    esp.close()
    psu.set_voltage(v_start)
    print(f"ALL DONE. Combined: {all_path}", flush=True)
    print("Output left ON, restored to", psu.query("VOLT?"), "V", flush=True)
    psu.local()
    psu.close()


if __name__ == "__main__":
    main()
