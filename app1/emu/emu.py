"""Drive an emulated SP-404MKII (dm-404's QEMU machine) from Python, for behaviour tests.

    from emu import Unit
    with Unit("app1/build/SP404MKII_APP1.bin") as u:
        u.boot()
        u.press("EXIT")
        assert u.page() == 1

dm-404 (github.com/nickpetty/dm-404) runs Roland's own APP1 in a QEMU fork. We use only its QEMU
build (qemu-system-arm with the sp404mk2 machine) and talk to it ourselves:
- the frontend link (TCP, frames of <type u8, 0, length u16 LE> + payload): keys in, the OLED out;
- QMP, QEMU's monitor protocol, to read guest memory while the unit runs (no halting).
See docs/app1/topics/emulator.md for how the emulator is built and what it can't do.

Environment: SP404_QEMU (qemu-system-arm), SP404_EMMC (a blank internal drive image; it is opened
with snapshot=on, so a test never changes it).
"""
import json
import os
import socket
import struct
import subprocess
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
QEMU = os.environ.get("SP404_QEMU", "")
EMMC = os.environ.get("SP404_EMMC", "")

# Matrix keys (row, column) from dm-404's frontend/panel.json; SHIFT comes from the BMC instead.
KEYS = json.load(open(os.path.join(HERE, "panel_keys.json")))
ANALOG = json.load(open(os.path.join(HERE, "panel_analog.json")))     # pads "1".."16", SUB PAD, CTRL 1-3
SHIFT_DOWN, SHIFT_UP = bytes.fromhex("00ffff01"), bytes.fromhex("00ffff00")

# Roland's state (v5.52), docs/app1/topics/ui-pages.md
CURRENT_PAGE = 0x80245880       # u16: the page id that shows


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Unit:
    def __init__(self, image, qemu=None, emmc=None, log=None):
        self.image, self.qemu, self.emmc = image, qemu or QEMU, emmc or EMMC
        if not (self.qemu and os.path.exists(self.qemu)):
            raise RuntimeError("set SP404_QEMU to dm-404's qemu-system-arm")
        if not (self.emmc and os.path.exists(self.emmc)):
            raise RuntimeError("set SP404_EMMC to a blank internal drive image")
        self.log = log
        self.screen_bytes = bytes(1024)
        self.frames = 0
        self.bmc = []                   # packets the unit sent to the BMC (LEDs, ...), hex
        self.lock = threading.Lock()
        self.proc = None

    # --- start and stop ---

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()

    def start(self):
        self.tmp = tempfile.TemporaryDirectory()
        flash = os.path.join(self.tmp.name, "flash.bin")      # erased: the unit's first start
        link_port, qmp_port = _free_port(), _free_port()
        args = [self.qemu, "-M", "sp404mk2,flash=%s,link=link" % flash, "-bios", self.image,
                "-chardev", "socket,id=link,host=127.0.0.1,port=%d,server=on,wait=on" % link_port,
                "-drive", "if=sd,index=1,format=raw,snapshot=on,file=" + self.emmc,
                "-qmp", "tcp:127.0.0.1:%d,server=on,wait=off" % qmp_port,
                "-nographic", "-monitor", "none", "-serial", "none"]
        out = open(self.log, "w") if self.log else subprocess.DEVNULL
        self.proc = subprocess.Popen(args, stdout=out, stderr=subprocess.STDOUT)
        self.link = self._connect(link_port)
        threading.Thread(target=self._reader, daemon=True).start()
        self.qmp = self._connect(qmp_port)
        self.qmp_file = self.qmp.makefile("rw")
        self.qmp_file.readline()                                # the greeting
        self._qmp("qmp_capabilities")

    def stop(self):
        if self.proc:
            self.proc.kill()
            self.proc.wait()
            self.proc = None
        if getattr(self, "tmp", None):
            self.tmp.cleanup()
            self.tmp = None

    def _connect(self, port):
        for _ in range(200):
            try:
                return socket.create_connection(("127.0.0.1", port))
            except OSError:
                if self.proc.poll() is not None:
                    raise RuntimeError("qemu exited with %d" % self.proc.returncode)
                time.sleep(0.05)
        raise RuntimeError("no connection on port %d" % port)

    # --- the link ---

    def _reader(self):
        buf = b""
        while True:
            try:
                d = self.link.recv(65536)
            except OSError:
                return
            if not d:
                return
            buf += d
            while len(buf) >= 4:
                t, _, n = struct.unpack_from("<BBH", buf)
                if len(buf) < 4 + n:
                    break
                p, buf = buf[4:4 + n], buf[4 + n:]
                with self.lock:
                    if t == 1:
                        self.screen_bytes = p
                        self.frames += 1
                    elif t == 3:
                        self.bmc.append(p.hex())

    def _send(self, t, payload):
        self.link.sendall(struct.pack("<BBH", t, 0, len(payload)) + payload)

    def key(self, name, down):
        if name == "SHIFT":
            self._send(0x83, SHIFT_DOWN if down else SHIFT_UP)
            return
        r, c = KEYS[name]
        self._send(0x81, bytes([r, c, 1 if down else 0]))

    def press(self, name, hold=0.15, after=0.4):
        """Tap a key the way a finger does (shorter presses can be missed), then let the UI run."""
        self.key(name, True)
        self.wait(hold)
        self.key(name, False)
        self.wait(after)

    def combo(self, held, name, after=0.4):
        """Press NAME while HELD is down (SHIFT + DEL, BANK B + BANK C, ...)."""
        self.key(held, True)
        self.wait(0.15)
        self.press(name, after=0.15)
        self.key(held, False)
        self.wait(after)

    def analog(self, name, value):
        adc, ch, mux = ANALOG[name]
        self._send(0x82, struct.pack("<BBBH", adc, ch, mux, value))

    def pad(self, name, hold=0.12, after=0.4, reading=40):
        """Hit pad NAME ("1".."16", "SUB PAD"). Pads read 4095 at rest and lower the harder they are
        pressed; a sample plays at its recorded level from 100 down (dm-404's measurements)."""
        self.analog(name, reading)
        self.wait(hold)
        self.analog(name, 4095)
        self.wait(after)

    def knob(self, name, value):
        """CTRL 1-3 to the reading VALUE 0..4095. Inverted: 4095 is the firmware's knob value 0 (fully
        left), 0 is 127 (fully right)."""
        self.analog(name, value)
        self.wait(0.3)

    def turn(self, detents, after=0.3):
        self._send(0x84, struct.pack("<b", detents))
        self.wait(after)

    def wait(self, seconds):
        time.sleep(seconds)

    # --- the screen ---

    def screen(self):
        """The OLED as 64 strings of 128 characters, '#' lit."""
        with self.lock:
            img = self.screen_bytes
        return ["".join("#" if img[y * 16 + x // 8] & (0x80 >> (x & 7)) else "." for x in range(128))
                for y in range(64)]

    def lit(self):
        with self.lock:
            img = self.screen_bytes
        return sum(bin(b).count("1") for b in img)

    # --- memory, through QMP ---

    def _qmp(self, cmd, **args):
        self.qmp_file.write(json.dumps({"execute": cmd, "arguments": args}) + "\n")
        self.qmp_file.flush()
        while True:
            r = json.loads(self.qmp_file.readline())
            if "return" in r:
                return r["return"]
            if "error" in r:
                raise RuntimeError(r["error"])

    def read(self, addr, n):
        """N bytes of guest memory at ADDR (as the CPU sees it)."""
        path = os.path.join(self.tmp.name, "mem.bin")
        self._qmp("memsave", val=addr, size=n, filename=path)
        return open(path, "rb").read()

    def u8(self, addr):
        return self.read(addr, 1)[0]

    def u16(self, addr):
        return struct.unpack("<H", self.read(addr, 2))[0]

    def u32(self, addr):
        return struct.unpack("<I", self.read(addr, 4))[0]

    def page(self):
        return self.u16(CURRENT_PAGE)

    # --- booting ---

    def boot(self, timeout=60):
        """Wait until the top screen (page 1) shows and has drawn something."""
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.page() == 1 and self.lit() > 50:
                    self.wait(1.0)
                    return
            except RuntimeError:
                pass
            if self.proc.poll() is not None:
                raise RuntimeError("qemu exited with %d" % self.proc.returncode)
            time.sleep(0.5)
        raise RuntimeError("no top screen after %d s (page %d)" % (timeout, self.page()))
