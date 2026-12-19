"""Compare notes in a WAV probe_tcache.py recorded: cmp_notes.py WAV MARK... (the MARK sizes it printed)."""
import sys, numpy as np
w = np.fromfile(sys.argv[1], dtype="<i2", offset=44)
marks = [int(x) for x in sys.argv[2:]]          # byte sizes after each play, first = start
segs = []
for a, b in zip(marks, marks[1:]):
    s = w[(a - 44) // 2:(b - 44) // 2].reshape(-1, 2).astype(np.int32)
    on = np.argmax(np.abs(s[:, 0]) > 200)
    segs.append(s[on:on + 48000 * 3])
    nz = np.nonzero(np.abs(s[:, 0]) > 200)[0]
    print("seg: onset %d, sounding %.2f s, peak %d" % (on, (nz[-1] - nz[0]) / 48000 if len(nz) else 0, np.abs(s).max()))
def cmp(i, j, name):
    a, b = segs[i], segs[j]; n = min(len(a), len(b))
    best = min(range(-64, 65), key=lambda k: np.abs(a[max(0,k):n-64+max(0,k)] - b[max(0,-k):n-64+max(0,-k)]).sum())
    d = np.abs(a[max(0,best):n-64+max(0,best)] - b[max(0,-best):n-64+max(0,-best)])
    print("%s: shift %d, max diff %d, samples differing %d of %d" % (name, best, d.max(), (d.max(axis=1) > 0).sum(), len(d)))
cmp(0, 1, "plain 1 vs 2"); cmp(1, 2, "plain 2 vs 3"); cmp(3, 4, "pitched live vs cached")
def where(i, j, name):
    a, b = segs[i], segs[j]; n = min(len(a), len(b))
    d = np.abs(a[:n] - b[:n]).max(axis=1)
    idx = np.nonzero(d)[0]
    nz = np.nonzero(np.abs(a[:n, 0]) > 200)[0]
    print("%s: first difference at %.3f s, last %.3f s; note sounds until %.3f s" % (name, idx[0] / 48000, idx[-1] / 48000, nz[-1] / 48000))
where(0, 1, "plain 1 vs 2"); where(3, 4, "pitched live vs cached")
