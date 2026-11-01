#!/usr/bin/env python3
"""mh2lm changes to an iOS root, on top of ios-mh2lm tools/sweet-root-tweaks.py.

  sudo mh2lm-root-tweaks.py MOUNTED_ROOT

launchd.plist: rename mediaserverd's Mach service com.apple.coremedia.capturesource
to ...capturesourcX (same length). sweet-root-tweaks.py sets MediaToolbox
StartRecorderServer=false, so mediaserverd never serves capture; the name stays
registered and FigCaptureSourceRemoteCopyCaptureSources clients wait for ever.
InCallService did, so the power-off / SOS UI never appeared (2026-11-01,
evidence/p4-16k-kernel). With the name gone the lookup fails at once.
Idempotent; the file keeps its size, owner and mode.
"""
import os, sys

OLD, NEW = b'com.apple.coremedia.capturesource', b'com.apple.coremedia.capturesourcX'


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    path = os.path.join(sys.argv[1], 'System/Library/xpc/launchd.plist')
    data = bytearray(open(path, 'rb').read())
    n_old, n_new = data.count(OLD), data.count(NEW)
    if n_new == 1 and n_old == 0:
        print('launchd.plist: capturesource already renamed')
        return
    if n_old != 1 or n_new != 0:
        sys.exit(f'launchd.plist: expected one {OLD.decode()}, found {n_old} (and {n_new} renamed)')
    i = data.find(OLD)
    data[i:i + len(OLD)] = NEW
    with open(path, 'r+b') as f:
        f.write(data)
    print(f'launchd.plist: {OLD.decode()} -> {NEW.decode()} at {i:#x}')


if __name__ == '__main__':
    main()
