#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with python3 test-sscregistrygen.py [qemu-aarch64 -L SYSROOT] ./sscregistrygen"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
def test():
    with tempfile.TemporaryDirectory() as base:
        src = Path(base) / 'input'
        out = Path(base) / 'output'
        src.mkdir()
        out.mkdir()
        def run(*items, fail=False):
            for file in src.iterdir():
                file.unlink()
            for i, item in enumerate(items):
                (src / f'{i}.json').write_text(json.dumps(item))
            result = subprocess.run([*sys.argv[1:], '-p', 'A', '-s', '1', src, out],
                                    capture_output=True, text=True, timeout=5)
            if fail:
                assert result.returncode == 1, result
            else:
                assert result.returncode == 0, result
            return result.stderr
        large = {'sensor': {'owner': 'common', '.cal': {'a': {'data': '100'}}, '.bus': {'id': 1}}}
        small = {'sensor': {'owner': 'common', '.cal': {'b': {'data': '2'}}}}
        bad = {'sensor': {'owner': 'other'}}
        assert 'sensor.owner' in run(large, bad, fail=True)
        assert 'sensor.owner' in run(bad, large, fail=True)
        assert not list(out.iterdir())
        assert 'sensor.cal.a' in run(large, {'sensor': {'.cal': {'a': 3}}}, fail=True)
        run({'../out-of-directory': {}}, fail=True)
        assert not (Path(base) / 'out-of-directory').exists()
        run(['invalid'], fail=True)
        assert not list(out.iterdir())
        for first, second in ((large, small), (small, large)):
            run(first, second, first, {'config': {'hw_platform': ['B']}, **bad},
                {'config': {'soc_id': ['2']}, **bad})
            result = {p.name: json.loads(p.read_bytes())[p.name] for p in out.iterdir()}
            ref = {'type': 'grp', 'ver': '0', 'data': ''}
            assert result == {'sensor': {'owner': 'common', 'cal': ref, 'bus': ref},
                              'sensor.cal': {'a': {'data': '100'}, 'b': {'data': '2'}},
                              'sensor.bus': {'id': 1}}, result
            run(bad, fail=True)
            assert json.loads((out / 'sensor').read_bytes())['sensor'] == result['sensor']
            for file in out.iterdir():
                file.unlink()
        print('Registry merge, filter, conflict and existing-file tests passed.')
if __name__ == '__main__':
    test()
