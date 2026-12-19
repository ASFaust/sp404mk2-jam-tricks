"""Offsets of fields in Vamp's state (struct vamp at VAMP_LOOP_RAM), as the ARM build lays them out:
compiled with arm-none-eabi-gcc at test time, so they follow vamp_state.h."""
import os
import struct
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PAYLOAD = os.path.join(HERE, "..", "payload")
BASE = 0x83FD0000                       # ram.h VAMP_LOOP_RAM
FIELDS = ["clock", "paused", "chords", "want_rec", "rec_asked", "rec_done", "looping", "recording", "track", "want_once", "muted", "heard_n", "tracks"]
TRACK_FIELDS = ["n", "cells", "length", "t0", "notes"]


def layout():
    src = '#include <stddef.h>\n#include "vamp_state.h"\nconst unsigned off[] = {\n'
    src += "".join("offsetof(struct vamp, %s),\n" % f for f in FIELDS)
    src += "sizeof(struct vtrack),\n"
    src += "".join("offsetof(struct vtrack, %s),\n" % f for f in TRACK_FIELDS) + "};\n"
    with tempfile.TemporaryDirectory() as tmp:
        c, o, b = (os.path.join(tmp, n) for n in ("l.c", "l.o", "l.bin"))
        open(c, "w").write(src)
        subprocess.run(["arm-none-eabi-gcc", "-mcpu=cortex-m7", "-mthumb", "-mfloat-abi=hard", "-mfpu=fpv5-d16",
                        "-O2", "-ffreestanding", "-I", PAYLOAD, "-c", c, "-o", o], check=True)
        subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", "-j", ".rodata", o, b], check=True)
        vals = struct.unpack("<%dI" % (len(FIELDS) + 1 + len(TRACK_FIELDS)), open(b, "rb").read())
    out = dict(zip(FIELDS, vals))
    out["vtrack_size"] = vals[len(FIELDS)]
    out.update({"track_" + f: v for f, v in zip(TRACK_FIELDS, vals[len(FIELDS) + 1:])})
    return out


if __name__ == "__main__":
    print(layout())
