#!/usr/bin/env python3
"""Keep programs compressed in RAM; mutable configuration stays in initramfs.

Never reads or writes a flash device. The ordinary staging root is preserved.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('rescue', type=Path)
args = parser.parse_args()
src, out = args.source.resolve(), args.output.resolve()
if src == out or out in src.parents or src in out.parents:
    raise SystemExit('Source and output must be separate directories')
if not (src/'init').is_file() or not args.rescue.is_file():
    raise SystemExit('Missing stage-two init or static rescue executable')
# Every packaging path, including incremental builds, verifies logging first.
subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] /
                'sdk/rootfs/provision-telemetry.py'), '--check', str(src)], check=True)
if out.exists():
    # Only replace a staging directory created by this packager.
    if not (out/'.ram-rootfs-staging').is_file():
        raise SystemExit('Refusing to replace an unrelated directory')
    shutil.rmtree(out)
out.mkdir()
(out/'.ram-rootfs-staging').touch()
programs = out.parent/'system-files'
if programs.exists():
    if not (programs/'.program-staging').is_file():
        raise SystemExit('Refusing to replace unrelated program staging')
    shutil.rmtree(programs)
programs.mkdir()
(programs/'.program-staging').touch()
for entry in src.iterdir():
    if entry.name in ('bin','sbin','lib','usr'):
        shutil.copytree(entry,programs/entry.name,symlinks=True)
        (out/entry.name).symlink_to('system/'+entry.name)
    elif entry.name == 'init':
        shutil.copy2(entry,out/'init-stage2')
    elif entry.is_symlink():
        (out/entry.name).symlink_to(entry.readlink())
    elif entry.is_dir():
        shutil.copytree(entry,out/entry.name,symlinks=True)
    else:
        shutil.copy2(entry,out/entry.name)
(out/'system').mkdir()
(out/'rescue').mkdir()
shutil.copy2(args.rescue,out/'rescue/busybox')
(out/'rescue/busybox').chmod(0o755)
subprocess.run(['mksquashfs',str(programs),str(out/'system.sqfs'),'-noappend',
                '-comp','xz','-b','131072','-all-root','-no-xattrs',
                '-processors','2','-no-progress'],check=True)
init = '''#!/rescue/busybox sh
# Read-only compressed programs; all mutable state remains RAM-only.
BB=/rescue/busybox
rescue() {
    # Keep PID 1 alive if the interactive shell exits. The non-interactive
    # parent waits for its child, which can acquire the serial controlling tty.
    while :; do
        $BB setsid -c $BB sh -l </dev/console >/dev/console 2>&1
    done
}
$BB mount -t devtmpfs devtmpfs /dev 2>/dev/null
if ! $BB mount -t squashfs -o loop,ro,nodev /system.sqfs /system; then
    echo 'init: compressed program mount failed; static rescue shell'
    rescue
fi
echo 'init: RAM program filesystem mounted read-only'
exec /bin/sh /init-stage2
echo 'init: stage-two exec failed; static rescue shell'
rescue
'''
(out/'init').write_text(init)
(out/'init').chmod(0o755)
logical=sum(p.stat().st_size for p in programs.rglob('*') if p.is_file() and not p.is_symlink())
packed=(out/'system.sqfs').stat().st_size+(out/'rescue/busybox').stat().st_size
record={'program_bytes_uncompressed':logical,'program_bytes_compressed_and_rescue':packed,
        'storage_reduction_bytes':logical-packed,
        'squashfs_sha256':hashlib.sha256((out/'system.sqfs').read_bytes()).hexdigest(),
        'runtime_ram_target_verified':False}
(out.parent/'ram-rootfs-manifest.json').write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps(record,indent=2))
