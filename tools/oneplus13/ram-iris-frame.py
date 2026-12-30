#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify Iris decoding from a normal desktop session using synthetic video only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time


def verify(raw):
    if len(raw) != 320 * 240 * 3 // 2:
        raise ValueError('Expected exactly one 320x240 YUV420 frame')
    for row in range(8, 232):
        for col, expected in enumerate((81, 145, 41, 235)):
            pos = 320 * row + 80 * col + 8
            if any(abs(v - expected) > 6 for v in raw[pos:pos + 64]):
                raise ValueError('Decoded luma mismatch')


def encode(frame, codec):
    if codec == 'h264':
        return frame
    options = {
        'hevc': ['-c:v', 'libx265', '-x265-params', 'log-level=error:pools=none:frame-threads=1', '-f', 'hevc'],
        'vp9': ['-c:v', 'libvpx-vp9', '-speed', '7', '-f', 'ivf'],
        'av1': ['-c:v', 'libaom-av1', '-cpu-used', '8', '-f', 'obu'],
    }
    # Transcode only to generate the synthetic input to the V4L2 client.
    cmd = ['ffmpeg', '-nostdin', '-loglevel', 'error', '-f', 'h264', '-i', 'pipe:0',
           '-frames:v', '1', '-threads', '1', *options[codec], 'pipe:1']
    raw = subprocess.run(cmd, input=frame, stdout=subprocess.PIPE, check=True, timeout=10).stdout
    if codec == 'vp9':
        if (raw[:4] != b'DKIF' or raw[8:12] != b'VP90' or
                int.from_bytes(raw[32:36], 'little') != len(raw) - 44):
            raise ValueError('Expected one VP9 IVF frame')
        raw = raw[44:]
    if not 16 <= len(raw) <= 16384:
        raise ValueError('Unexpected compressed size')
    return raw


def pack_clip(raw, packets, ivf=False):
    """Bounded, in-order access units from ffprobe, with no container headers."""
    if len(packets) != 16 or len(raw) > 65536:
        raise ValueError('Unexpected clip size')
    if ivf and (raw[:4] != b'DKIF' or raw[8:12] not in (b'VP90', b'AV01')):
        raise ValueError('Invalid IVF')
    pos = 32 if ivf else 0
    out = bytearray()
    for i, packet in enumerate(packets):
        size = int(packet['size'])
        if (not 0 < size <= 16384 or int(packet['pos']) != pos or
                ('K' in packet['flags']) != (i == 0)):
            raise ValueError('Expected one keyframe and 15 inter frames')
        if ivf:
            if int.from_bytes(raw[pos:pos+4], 'little') != size:
                raise ValueError('IVF size mismatch')
            pos += 12
        out.extend(size.to_bytes(4, 'little'))
        out.extend(raw[pos:pos+size])
        pos += size
    if pos != len(raw) or len(out) > 65536:
        raise ValueError('Truncated or trailing data')
    return bytes(out)


def encode_clip(codec):
    # Rotate the four luma values on each frame to catch repeated or stale output.
    # Disable reordering to pair CAPTURE timestamps with the submitted frames.
    options = {
        'h264': ['-c:v', 'libx264', '-x264-params', 'bframes=0:scenecut=0', '-f', 'h264'],
        'hevc': ['-c:v', 'libx265', '-x265-params',
                 'log-level=error:pools=none:frame-threads=1:bframes=0:scenecut=0', '-f', 'hevc'],
        'vp9': ['-c:v', 'libvpx-vp9', '-speed', '7', '-lag-in-frames', '0', '-f', 'ivf'],
        'av1': ['-c:v', 'libaom-av1', '-cpu-used', '8', '-lag-in-frames', '0', '-f', 'ivf'],
    }[codec]
    values = (81, 145, 41, 235)
    source = b''.join(bytes(v for v in values[i:] + values[:i] for _ in range(80)) * 240
                      + bytes([128]) * (320 * 120) for i in range(4)) * 4
    cmd = ['ffmpeg', '-nostdin', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'yuv420p',
           '-s', '320x240', '-i', 'pipe:0', '-frames:v', '16', '-threads', '1', '-g', '64',
           '-crf', '10', *options, 'pipe:1']
    raw = subprocess.run(cmd, input=source, stdout=subprocess.PIPE, check=True, timeout=15).stdout
    probe = ['ffprobe', '-loglevel', 'error', '-f', options[-1], '-show_packets',
             '-show_entries', 'packet=pos,size,flags', '-of', 'json', 'pipe:0']
    result = subprocess.run(probe, input=raw, stdout=subprocess.PIPE, check=True, timeout=8)
    return pack_clip(raw, json.loads(result.stdout)['packets'], options[-1] == 'ivf')


def direct(client, video, frame, series=False, clip=False):
    with tempfile.TemporaryDirectory() as tmp:
        for codec in ('h264', 'hevc', 'vp9', 'av1'):
            fixture = Path(tmp)/codec
            fixture.write_bytes(encode_clip(codec) if clip else encode(frame, codec))
            mode = '--desktop-clip' if clip else '--desktop-series' if series else '--desktop'
            result = subprocess.run([client.resolve(), mode, codec, video, fixture],
                                    env=dict(os.environ, ONEPLUS13_DESKTOP_IRIS='1'),
                                    text=True, capture_output=True, timeout=24)
            rows = [line.split(' ', 1)[1] for line in result.stdout.splitlines()
                    if line.startswith('IRIS_FRAME_RESULT ')]
            if (result.returncode or len(rows) != 1 or
                    ((series or clip) and 'IRIS_SEQUENCE 16/16 verified' not in result.stdout.splitlines()) or
                    'IRIS_FIRMWARE_SESSION_OPENED' not in result.stdout or
                    json.loads(rows[0]) != dict(frame_verified=True, streams_stopped=True,
                                                software_fallback=False, frame_width=320, frame_height=240)):
                raise RuntimeError(f'{codec}: {result.stderr[-300:]}')
            print(codec, 16 if series or clip else 1, 'frames verified through Iris, streams stopped', flush=True)


def compare_frames(reference, actual, count, frame_bytes):
    if len(reference) != count * frame_bytes or len(actual) != len(reference):
        raise ValueError(f'Expected {count} complete frames of {frame_bytes} bytes')
    if actual != reference:
        raise ValueError('Hardware and reference frames differ')


def compare_player(binary):
    """Force the named hardware decoders. Software is only a separate reference."""
    for codec, encoder, options in (
        ('h264', 'libx264', ['-preset', 'veryfast', '-x264-params', 'scenecut=0']),
        ('hevc', 'libx265', ['-preset', 'ultrafast', '-x265-params',
                             'scenecut=0:pools=2:log-level=error']),
    ):
        args = ['-nostdin', '-v', 'error', '-threads', '2', '-f']
        cmd = ['ffmpeg', *args, 'lavfi', '-i', 'testsrc2=size=1280x720:rate=30',
               '-frames:v', '90', '-threads', '2', '-c:v', encoder, *options,
               '-bf', '2', '-g', '30', '-pix_fmt', 'yuv420p', '-f', codec, 'pipe:1']
        clip = subprocess.run(cmd, stdout=subprocess.PIPE, timeout=25, check=True).stdout
        probe = ['ffprobe', '-v', 'error', '-f', codec, '-select_streams', 'v',
                 '-show_entries', 'frame=pict_type', '-of', 'json', 'pipe:0']
        info = subprocess.run(probe, input=clip, stdout=subprocess.PIPE, timeout=15, check=True)
        types = [f['pict_type'] for f in json.loads(info.stdout)['frames']]
        if len(types) != 90 or types.count('I') != 3 or 'B' not in types:
            raise ValueError('Expected three groups of pictures with B frames')

        def decode(executable, decoder):
            cmd = [executable, *args, codec, '-c:v', decoder, '-i', 'pipe:0',
                   '-fps_mode', 'passthrough', '-threads', '1', '-pix_fmt', 'nv12',
                   '-f', 'rawvideo', 'pipe:1']
            return subprocess.run(cmd, input=clip, stdout=subprocess.PIPE,
                                  timeout=25, check=True).stdout

        compare_frames(decode('ffmpeg', codec), decode(binary.resolve(), codec + '_v4l2m2m'),
                       90, 1280 * 720 * 3 // 2)
        print(codec, '90 NV12 frames match, including', types.count('B'), 'B frames', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture', type=Path, help='devices/oneplus13/video/synthetic-avc-bars.json')
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--client', type=Path, help='Compiled video-draft/decode-one-frame.c')
    choice.add_argument('--compare-player', type=Path, metavar='FFMPEG',
                        help='Compare H.264 and HEVC V4L2 playback against 720p reference frames')
    choice.add_argument('--ffmpeg', action='store_true', help='Test the FFmpeg V4L2 wrapper separately')
    sequence = parser.add_mutually_exclusive_group()
    sequence.add_argument('--clip', action='store_true',
                          help='Decode a changing test card with 15 dependent frames per codec')
    sequence.add_argument('--series', action='store_true',
                        help='Replay 16 independent frames per codec with distinct timestamps')
    args = parser.parse_args()
    if (args.series or args.clip) and not args.client:
        parser.error('--series and --clip require --client')
    frame = bytes.fromhex(json.loads(args.fixture.read_text())['hex'])
    if hashlib.sha256(frame).hexdigest() != '9abde2249b25b41fdd959f5d94901a0c865c5be2d242617991a77875cf3cb4d0':
        raise ValueError('Unexpected test card')
    if os.geteuid() == 0 or not Path('/run/oneplus13/ram-session').exists():
        raise RuntimeError('Run as a desktop user in RAMOS')
    nodes = list(Path('/sys/class/video4linux').glob('video*'))
    decoder, = [p for p in nodes if (p/'name').read_text().strip() == 'qcom-iris-decoder']
    device = decoder/'device'
    if (device/'driver').resolve().name != 'qcom-iris' or not str(
            (device/'of_node').resolve()).endswith('/soc@0/video-codec@aa00000'):
        raise ValueError('Expected SM8750 Iris')
    if any((p/'device').resolve() != device.resolve() for p in nodes):
        raise ValueError('Additional video devices present')
    fw = Path('/usr/lib/firmware/qcom/sm8750/oneplus/dodge/vpu35_4v.mbn')
    if hashlib.sha256(fw.read_bytes()).hexdigest() != 'e1b2cb6de867893537fe6a1ffba312c2a2949402ca9892d393e2f40de255690a':
        raise ValueError('Unexpected VPU firmware')
    video = Path('/dev') / decoder.name
    if not os.access(video, os.R_OK | os.W_OK):
        raise PermissionError(video)
    if args.compare_player:
        compare_player(args.compare_player)
    elif args.client:
        direct(args.client, video, frame, args.series, args.clip)
    else:
        # Repeat IDRs for decoder priming. No automatic or software decoder.
        cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'warning', '-f', 'h264',
               '-c:v', 'h264_v4l2m2m', '-i', 'pipe:0', '-frames:v', '1', '-threads', '1',
               '-pix_fmt', 'yuv420p', '-f', 'rawvideo', 'pipe:1']
        result = subprocess.run(cmd, input=frame * 16, stdout=subprocess.PIPE, check=True, timeout=20)
        verify(result.stdout)
        print('Iris V4L2 H.264 luma verified at 320x240', flush=True)
    for _ in range(40):
        if (device/'power/runtime_status').read_text().strip() == 'suspended':
            print('Iris autosuspended')
            return
        time.sleep(.2)
    raise RuntimeError('Iris did not autosuspend within eight seconds')


if __name__ == '__main__':
    main()
