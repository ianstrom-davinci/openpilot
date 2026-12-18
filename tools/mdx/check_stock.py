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
DBC_BASE = '1ed5c2331c72d832ad39affeb09ad2eb684f75f6'
# SHA-256 of the complete upstream `git ls-files --stage -z` manifests. These
# include modes, paths and object IDs, never authors, timestamps or Git history.
# sunnypilot/sunnypilot a5e55a425449d09d4f977f56d9a513b75b7e183c; sunnypilot/opendbc DBC_BASE above.
APP_MANIFEST = '696023f4078474ba58ffa7c0bac3d2a6f9c0d148d8f625fb523acb410d51a439'
DBC_MANIFEST = 'f5fd0a567af16f37f1d74d2daad7846f52698e1ea8776738061856dd7bafc89e'
# Original and separately reviewed object IDs. No wildcard exceptions for
# planners, model selection, pedal maps, controller code or safety policies.
APP_EDITS = {
  '.gitmodules': ('31b566f17c737671c99843cbbd6b778e4773a09c', '15757ae581304b58c0095b41516f7d1b06aa12a2'),
  'openpilot/selfdrive/car/card.py': ('fdb69fb660a7d5502b25a4e7ad136b6629601b19', '348a444eb65f4927ac0ac1681dd835ecb7ed130a'),
}
DBC_EDITS = {
  'opendbc/car/honda/carcontroller.py': ('229768ea70afb01cab88b7f650fec9b740797737', '8c40306d43b31581af63230f718e1af7cff2960a'),
  'opendbc/car/honda/interface.py': ('f294e4f89169112aa45975f0ca90ca21c2466e43', '6036418594d57b06492d61e44f046a906057fb4a'),
}
ADDITION_BLOBS = {
  'tools/mdx/check_startup.py': '2fd8dcf2b6714ae4eb229b8844453370a0a4640e',
  'opendbc/car/honda/mdx_startup.py': '5453563ab9603c4be478f3d38f2073543541ee14',
  'opendbc/car/honda/mdx_simulation.py': '9e32dfa2e311db4c76b7080b95f00f0aa444dfa6',
  'opendbc/car/honda/tests/test_mdx_startup.py': '1ecbd74776f7110c8f37bf674fee54c83c1ffebf',
  '.github/workflows/mdx-verify-arm64.yaml': '151e50f188da33bb8de88b8970fdd7c95eacf6c4',
  'opendbc/car/honda/mdx_replay.py': 'd8676b18d4b08160c89827ceb77a08e62184218b',
  'opendbc/car/honda/tests/test_mdx_replay.py': '4e64ddee708172ad0f20ab9098b36083a9c8f3b5',
  'opendbc/car/honda/tests/test_mdx_passive.py': '4f6daba6e205be58d9aedd5759405c859f1bc458',
}
APP_EXTRA = {'MDX-DEVELOPMENT.md', 'tools/mdx/check_stock.py', 'tools/mdx/check_startup.py', '.github/workflows/mdx-verify-arm64.yaml'}
DBC_EXTRA = {
  'MDX-DEVELOPMENT.md', 'opendbc/car/honda/mdx_replay.py', 'opendbc/car/honda/mdx_startup.py', 'opendbc/car/honda/mdx_simulation.py',
  'opendbc/car/honda/tests/test_mdx_passive.py', 'opendbc/car/honda/tests/test_mdx_replay.py', 'opendbc/car/honda/tests/test_mdx_startup.py',
}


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
