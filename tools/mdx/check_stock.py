"""Fail on tuning drift from the pinned upstreams, even in shallow checkouts.

Run after staging the intended changes, or on clean committed branches. This
checks sources and model pointers, not installed preferences or model execution.
"""
import hashlib
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
DBC = ROOT / 'opendbc_repo'
DBC_BASE = 'bce48b33482ade404091adcf06f5e3d601769bb4'
# SHA-256 of the complete upstream `git ls-files --stage -z` manifests. These
# include modes, paths and object IDs, never authors, timestamps or Git history.
# sunnypilot/sunnypilot 273a337e4017665a383d8dbbc1f2fd9735d769a9; sunnypilot/opendbc DBC_BASE above.
APP_MANIFEST = '5ce16747d139f0197cc58cc9a2733c17a965c6ac2d9e10b38a6bce9c785ba118'
DBC_MANIFEST = 'c6788e508ef8538d60525e0b39a083ebb7aa2b26539c6bc14562fa9622dda9af'
# Original and separately reviewed object IDs. No wildcard exceptions for
# planners, model selection, pedal maps, controller code or safety policies.
APP_EDITS = {
  '.gitmodules': ('700963bd4e03e60d785ef32dda2f9fbb64682027', '782da548a2dc56f6f44264f16463d38e11f8a695'),
  'openpilot/selfdrive/car/card.py': ('fdb69fb660a7d5502b25a4e7ad136b6629601b19', 'ae65529e8fb0c5c068cfd9d6303cfb90b83adc2b'),
}
DBC_EDITS = {
  'opendbc/car/honda/carcontroller.py': ('229768ea70afb01cab88b7f650fec9b740797737', '8c40306d43b31581af63230f718e1af7cff2960a'),
  'opendbc/car/honda/interface.py': ('f294e4f89169112aa45975f0ca90ca21c2466e43', '26450f56eee964a2d2b758c22ee3dd318884200a'),
}
ADDITION_BLOBS = {
  '.github/workflows/mdx-verify-arm64.yaml': '8a31edc6b22eab593a039015ec982fbfd758bb88',
  'opendbc/car/honda/mdx_replay.py': '5e4b5116cd96cf2827bc4a410ed6a89256e50696',
  'opendbc/car/honda/tests/test_mdx_replay.py': 'b2a37445ac1aa56dbf7bfaef90f875792db7e8f1',
  'opendbc/car/honda/tests/test_mdx_passive.py': '10523d353ff7e56b058673a2c4432159c1db8d01',
}
APP_EXTRA = {'MDX-DEVELOPMENT.md', 'tools/mdx/check_stock.py', '.github/workflows/mdx-verify-arm64.yaml'}
DBC_EXTRA = {'MDX-DEVELOPMENT.md', 'opendbc/car/honda/mdx_replay.py', 'opendbc/car/honda/tests/test_mdx_passive.py',
             'opendbc/car/honda/tests/test_mdx_replay.py'}


def git(root, *args):
  return subprocess.check_output(['git', '-C', str(root), *args])


def check(root, expected, edits, extra):
  if Path(os.fsdecode(git(root, 'rev-parse', '--show-toplevel').strip())).resolve() != root:
    raise SystemExit(f'Initialize the Git checkout at {root}')
  dirty = git(root, 'diff', '--name-only', '--ignore-submodules=dirty', '-z') + git(root, 'ls-files', '--others', '--exclude-standard', '-z')
  if dirty:
    raise SystemExit(f'{root.name}: unstaged or untracked file: {os.fsdecode(dirty.split(bytes(1))[0])}')
  digest = hashlib.sha256()
  seen = set()
  for entry in git(root, 'ls-files', '--stage', '-z').split(b'\0'):
    if not entry:
      continue
    metadata, path = entry.split(b'\t', 1)
    mode, oid, stage = metadata.split()
    name = os.fsdecode(path)
    if stage != b'0':
      raise SystemExit(f'Unmerged: {name}')
    seen.add(name)
    if name in extra:
      if name in ADDITION_BLOBS and oid.decode() != ADDITION_BLOBS[name]:
        raise SystemExit(f'Unreviewed addition: {name}')
      if mode != b'100644':
        raise SystemExit(f'Unexpected extra file mode: {name}')
      continue
    if name in edits:
      original, reviewed = edits[name]
      if oid.decode() != reviewed:
        raise SystemExit(f'Unreviewed MDX change: {name}')
      entry = mode + b' ' + original.encode() + b' 0\t' + path
    digest.update(entry + b'\0')
  if not (extra | edits.keys()) <= seen or digest.hexdigest() != expected:
    raise SystemExit(f'{root.name}: source manifest differs from pinned upstream outside reviewed changes')
  print(f'{root.name}: verified {len(seen)} index entries against pinned upstream and reviewed MDX changes')


def main():
  legacy = ROOT / 'openpilot/sunnypilot/selfdrive/controls/lib/accel_boost.py'
  if legacy.exists() or legacy.is_symlink():
    raise SystemExit('Unexpected legacy acceleration override')
  check(DBC, DBC_MANIFEST, DBC_EDITS, DBC_EXTRA)
  library = git(DBC, 'rev-parse', 'HEAD').decode().strip()
  check(ROOT, APP_MANIFEST, {**APP_EDITS, 'opendbc_repo': (DBC_BASE, library)}, APP_EXTRA)
  if git(DBC, 'diff', '--cached', '--name-only', 'HEAD'):
    raise SystemExit('Vehicle library has staged changes not captured by the gitlink')
  if 'DEFAULT_MODEL = "Scarab"' not in (ROOT / 'openpilot/sunnypilot/models/model_name.py').read_text().splitlines():
    raise SystemExit('Unexpected default model')
  params = (ROOT / 'openpilot/common/params_keys.h').read_text().splitlines()
  if not any('"LongitudinalPersonality"' in line and 'LongitudinalPersonality::STANDARD' in line for line in params):
    raise SystemExit('Unexpected personality default')
  print('Stock sunnypilot 1.0 sources: Scarab / Standard defaults. Device settings and model execution not checked.')


if __name__ == '__main__':
  main()
