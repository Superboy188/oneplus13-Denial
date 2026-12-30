#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Assemble local static Dodge desktop data, independent of the rootfs and kernel."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

BOARD = Path(__file__).resolve().parents[2] / 'devices/oneplus13'
FW = 'usr/lib/firmware/'
TPLG = 'qcom/sm8750/OnePlus13-Audio-Probe-tplg.bin'
ALLOWED = re.compile(
    r'firmware/(?:ath12k/WCN7860/hw2\.0/(?:amss\.bin|aux_ucode\.bin|bdwlan\.elf|board-2\.bin|'
    r'm3\.bin|qdss\.cfg|regdb\.bin)|qca/(?:gngbtfw20\.mbn|gngbtnv20\.bin)|'
    r'qcom/(?:gen80000_(?:gmu\.bin|[as]qe\.fw)|sm8750/(?:erhai/adsp(?:_dtb)?\.(?:mdt|b[0-9]{2})|'
    r'oneplus/dodge/(?:gen80000_zap|vpu35_4v)\.mbn)))')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def contents(topology):
    base = BOARD / 'qualified-data'
    records = json.loads((base/'manifest.json').read_bytes())['files']
    files = {}
    for name, record in records.items():
        if not ALLOWED.fullmatch(name) and name != 'display-profile.bin':
            continue
        rel = (name.removeprefix('firmware/') if name.startswith('firmware/') else
               'qcom/sm8750/oneplus/dodge/aa569-spr-v1.bin')
        files[FW + rel] = (base/name, record['sha256'])
    if len(files) != 73:
        raise ValueError('Unexpected desktop firmware set')
    files[FW + TPLG] = (topology, '22672b87e08bd51cc7e6cff5130d71a43222ee1994f1ef959d526505fdce8261')
    files[FW + 'awinic/oneplus13/aw88461_acf.bin'] = (
        BOARD/'audio/aw88461_acf.bin', '941f23e9e315820a01170a97dbb0c88382c46a548993e5d2ca98c7619b1b1847')
    for name in ('usr/share/alsa/ucm2/conf.d/sm8750/OnePlus13-Audio-Probe.conf',
                 'usr/share/alsa/ucm2/Qualcomm/sm8750/OnePlus13/HiFi.conf',
                 'usr/lib/udev/rules.d/70-oneplus13-peripherals.rules'):
        src = BOARD / ('standard' if name.endswith('.rules') else 'audio') / Path(name).name
        files[name] = (src, None)
    return files


def build(topology, output):
    files = contents(topology)
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        archive = Path(tmp)/'device.tar'
        with tarfile.open(archive, 'w', format=tarfile.USTAR_FORMAT) as tar:
            expected = {}
            for name, (path, pinned) in sorted(files.items()):
                data = path.read_bytes()
                if not data or (pinned and digest(data) != pinned):
                    raise ValueError('Unexpected device data in ' + name)
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
                expected[name] = digest(data)
        packed = archive.with_suffix('.tar.zst')
        subprocess.run(['zstd', '-q', '-T1', '-o', packed, archive], check=True)
        with subprocess.Popen(['zstd', '-qdc', packed], stdout=subprocess.PIPE) as proc:
            with tarfile.open(fileobj=proc.stdout, mode='r|') as tar:
                for member in tar:
                    if (not member.isfile() or member.mode != 0o644 or member.uid or member.gid or
                            digest(tar.extractfile(member).read()) != expected.pop(member.name)):
                        raise ValueError(member.name)
            proc.stdout.read()
            if proc.wait() or expected:
                raise ValueError('Incomplete device package')
        output.hardlink_to(packed)
        print(digest(output.read_bytes()), output, len(files), 'static files')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--topology', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build(args.topology, args.output)
