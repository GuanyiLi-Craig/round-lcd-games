"""Minimal GC9A01 driver for the Waveshare RP2040-Touch-LCD-1.28 (240x240 round IPS).

Pins (touch variant, checked against the schematic): DC=GP8, CS=GP9, SCK=GP10, MOSI=GP11,
SDO=GP12 (must be held high), RST=GP13, BL=GP25, on SPI1.
"""
import time
import machine
from machine import Pin, SPI, PWM

WIDTH = HEIGHT = 240


def rgb(r, g, b):
    """RGB888 -> RGB565, byte-swapped so framebuf's little-endian store goes out MSB first."""
    c = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
    return ((c & 0xFF) << 8) | (c >> 8)


_INIT = (
    (0xEF, b""), (0xEB, b"\x14"), (0xFE, b""), (0xEF, b""), (0xEB, b"\x14"),
    (0x84, b"\x40"), (0x85, b"\xFF"), (0x86, b"\xFF"), (0x87, b"\xFF"), (0x88, b"\x0A"),
    (0x89, b"\x21"), (0x8A, b"\x00"), (0x8B, b"\x80"), (0x8C, b"\x01"), (0x8D, b"\x01"),
    (0x8E, b"\xFF"), (0x8F, b"\xFF"), (0xB6, b"\x00\x20"),
    (0x36, b"\x08"),  # MADCTL: BGR order, no mirroring
    (0x3A, b"\x05"),  # 16 bits/pixel
    (0x90, b"\x08\x08\x08\x08"), (0xBD, b"\x06"), (0xBC, b"\x00"), (0xFF, b"\x60\x01\x04"),
    (0xC3, b"\x13"), (0xC4, b"\x13"), (0xC9, b"\x22"), (0xBE, b"\x11"), (0xE1, b"\x10\x0E"),
    (0xDF, b"\x21\x0C\x02"),
    (0xF0, b"\x45\x09\x08\x08\x26\x2A"), (0xF1, b"\x43\x70\x72\x36\x37\x6F"),
    (0xF2, b"\x45\x09\x08\x08\x26\x2A"), (0xF3, b"\x43\x70\x72\x36\x37\x6F"),
    (0xED, b"\x1B\x0B"), (0xAE, b"\x77"), (0xCD, b"\x63"),
    (0x70, b"\x07\x07\x04\x0E\x0F\x09\x07\x08\x03"), (0xE8, b"\x34"),
    (0x62, b"\x18\x0D\x71\xED\x70\x70\x18\x0F\x71\xEF\x70\x70"),
    (0x63, b"\x18\x11\x71\xF1\x70\x70\x18\x13\x71\xF3\x70\x70"),
    (0x64, b"\x28\x29\xF1\x01\xF1\x00\x07"),
    (0x66, b"\x3C\x00\xCD\x67\x45\x45\x10\x00\x00\x00"),
    (0x67, b"\x00\x3C\x00\x00\x00\x01\x54\x10\x32\x98"),
    (0x74, b"\x10\x85\x80\x00\x00\x4E\x00"), (0x98, b"\x3E\x07"),
    (0x35, b""),  # tearing effect line on
    (0x21, b""),  # display inversion on (this IPS panel needs it)
)


_CLK_PERI_CTRL = 0x40008048  # RP2040 clocks block: clk_peri control register


def _peri_clock_from_sys():
    """MicroPython 1.2x runs clk_peri (SPI/UART clock) from the 48 MHz USB PLL, which caps
    SPI at 24 MHz. Switch it to clk_sys (125 MHz) so SPI can run at 62.5 MHz.
    The SDK still believes clk_peri is 48 MHz, so a requested 24 MHz really comes out as
    62.5 MHz. Nothing else here uses clk_peri (the REPL is USB, not UART)."""
    v = machine.mem32[_CLK_PERI_CTRL]
    if (v >> 5) & 7 == 0:
        return  # already on clk_sys
    machine.mem32[_CLK_PERI_CTRL] = v & ~(1 << 11)              # disable
    time.sleep_us(10)
    machine.mem32[_CLK_PERI_CTRL] = v & ~(1 << 11) & ~(7 << 5)  # aux source = clk_sys
    machine.mem32[_CLK_PERI_CTRL] = (v & ~(7 << 5)) | (1 << 11)  # enable


class GC9A01:
    def __init__(self, fast_spi=True, brightness=0.6):
        if fast_spi:
            _peri_clock_from_sys()
        # SPI first: rp2 defaults SPI1 MISO to GP8, and creating the DC pin afterwards takes GP8 back.
        self.spi = SPI(1, baudrate=24_000_000, polarity=0, phase=0, sck=Pin(10), mosi=Pin(11))
        self.dc = Pin(8, Pin.OUT, value=1)
        self.cs = Pin(9, Pin.OUT, value=1)
        self.rst = Pin(13, Pin.OUT, value=1)
        # GP12 is wired to the panel's SDO pin (LCD_MISO on the schematic). It must be held
        # high: left at the RP2040's power-on pull-down, the panel ignores the whole init
        # and stays black after a cold boot. We never read from the panel, so drive it.
        self.sdo = Pin(12, Pin.OUT, value=1)
        self.bl = PWM(Pin(25))
        self.bl.freq(1000)
        self.bl.duty_u16(0)
        self.reset()
        for cmd, data in _INIT:
            self.cmd(cmd, data)
        self.cmd(0x11)  # sleep out
        time.sleep_ms(120)
        self.cmd(0x29)  # display on
        time.sleep_ms(20)
        self.brightness(brightness)

    def reset(self):
        self.rst(1)
        time.sleep_ms(10)
        self.rst(0)
        time.sleep_ms(10)
        self.rst(1)
        time.sleep_ms(120)

    def brightness(self, level):
        self.bl.duty_u16(int(max(0.0, min(1.0, level)) * 65535))

    def sleep(self):
        """Backlight off, display off, panel in sleep mode (its lowest power state)."""
        self.brightness(0)
        self.cmd(0x28)  # display off
        self.cmd(0x10)  # sleep in
        time.sleep_ms(5)

    def wake(self):
        """Out of sleep; set the brightness again afterwards."""
        self.cmd(0x11)  # sleep out
        time.sleep_ms(120)
        self.cmd(0x29)  # display on

    def cmd(self, c, data=b""):
        self.cs(0)
        self.dc(0)
        self.spi.write(bytes((c,)))
        if data:
            self.dc(1)
            self.spi.write(data)
        self.cs(1)

    def show(self, buf, between=None, x0=0, y0=0, x1=WIDTH - 1, y1=HEIGHT - 1, rows=16):
        """Send the rectangle x0..x1, y0..y1 (inclusive) of a full-screen 240x240 RGB565
        buffer. `between()` runs after every `rows` lines so the caller can keep polling
        sensors while the frame goes out. Full-width strips are much faster than a narrow
        window, which costs one SPI call per row."""
        self.cmd(0x2A, bytes((0, x0, 0, x1)))
        self.cmd(0x2B, bytes((0, y0, 0, y1)))
        self.cs(0)
        self.dc(0)
        self.spi.write(b"\x2C")
        self.dc(1)
        mv = memoryview(buf)
        stride = WIDTH * 2
        if x0 == 0 and x1 == WIDTH - 1:
            step = stride * rows
            for i in range(y0 * stride, (y1 + 1) * stride, step):
                self.spi.write(mv[i:min(i + step, (y1 + 1) * stride)])
                if between:
                    between()
        else:
            a = x0 * 2
            b = (x1 + 1) * 2
            for y in range(y0, y1 + 1):
                o = y * stride
                self.spi.write(mv[o + a:o + b])
                if between and (y - y0) % rows == rows - 1:
                    between()
        self.cs(1)
