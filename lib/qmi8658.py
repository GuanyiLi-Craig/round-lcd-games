"""Minimal QMI8658 6-axis IMU driver (accelerometer + gyroscope), I2C1 on GP6/GP7."""
import struct
import time

ACC_LSB_PER_G = 8192     # +-4 g
GYRO_LSB_PER_DPS = 32    # +-1024 dps


class QMI8658:
    def __init__(self, i2c, addr=None):
        self.i2c = i2c
        found = i2c.scan()
        if addr is None:
            addr = 0x6B if 0x6B in found else 0x6A
        self.addr = addr
        who = self._r(0x00)
        if who != 0x05:
            raise OSError("QMI8658 not found at 0x%02X (WHO_AM_I=0x%02X, bus has %s)"
                          % (addr, who, [hex(a) for a in found]))
        self._w(0x60, 0xB0)      # soft reset
        time.sleep_ms(30)
        self._w(0x02, 0x40)      # CTRL1: register auto-increment, little-endian
        self._w(0x03, 0x14)      # CTRL2: accel +-4 g, 470 Hz
        self._w(0x04, 0x64)      # CTRL3: gyro +-1024 dps, 470 Hz
        self._w(0x06, 0x00)      # CTRL5: low-pass filters off
        self._w(0x08, 0x03)      # CTRL7: accel + gyro on
        self.buf = bytearray(12)
        # The first samples after power-up read as all zeros; wait for real data.
        t0 = time.ticks_ms()
        while not any(self.read_raw()) and time.ticks_diff(time.ticks_ms(), t0) < 500:
            time.sleep_ms(5)

    def _r(self, reg):
        return self.i2c.readfrom_mem(self.addr, reg, 1)[0]

    def _w(self, reg, val):
        self.i2c.writeto_mem(self.addr, reg, bytes((val,)))

    def read_raw(self):
        """(ax, ay, az, gx, gy, gz) as raw signed 16-bit counts."""
        self.i2c.readfrom_mem_into(self.addr, 0x35, self.buf)
        return struct.unpack("<6h", self.buf)
