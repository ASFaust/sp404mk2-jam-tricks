# Feature roadmap

| Feature | State | Notes |
|---|---|---|
| Scale pads and chromatic voices | Tested on device | [Chromatic mode](topics/chromatic-mode.md) |
| Effects screen without timeout | Tested on device | [Effects timeout](topics/effects-timeout.md) |
| VARI Plus time stretch | Tested on device | [Time stretch](topics/time-stretch.md) |
| Guitar tuner | Tested on device | [Tuner](topics/tuner.md) |
| Browser patcher | Published for v5.52; pattern resolver for other releases, untested on the device | [Web patcher](topics/web-patcher.md) |
| Vamp: pattern-recognizing note looper for chromatic mode (working title) | Planning; recognition prototype first | [Vamp](topics/vamp.md) |
| Free-length / multitrack looper | Paused; UX design required before implementation | [Looper](topics/looper.md) |
| Smooth sample loops | Parked; needs audio memory | [Sample loops](topics/sample-loop.md) |

Development aids: [CPU meter](topics/cpu-meter.md) and [custom pages](topics/custom-pages.md).

For other firmware versions, payload state has moved out of the region-9 tail and the page
resolves patch sites by pattern. `make_image.py` still accepts only the known original
v5.52 image.
