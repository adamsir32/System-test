"""Import the fixed N65536 ModRaise stage into the existing Linux ST runtime."""
import re
import shutil
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from import_package import import_package

def main():
    build = ROOT / 'build'
    stem = 'ckks_modraise_n65536'
    spec = dict(scheme='ckks', program_stem=stem, operation='modraise_q0',
                degree=65536, level=19, case_id='09_01_ckks_modraise')
    target = build / 'imported' / 'ckks-modraise'
    with TemporaryDirectory(dir=build) as temporary:
        work = Path(temporary)
        with tarfile.open(ROOT / 'packages/ckks-modraise.tar.gz') as archive:
            archive.extractall(work, filter='data')
        gen = work / 'imported'
        meta = import_package(work / 'ckks-modraise', gen, spec)
        source = (gen / (stem + '.c')).read_text()
        marker = 'int hpu_run_' + stem + '(void) {'
        if source.count(marker) != 1:
            raise ValueError('fixed ModRaise entry missing')
        fixed = re.sub(r'^\s*\(void\)hpu_program_\w+_resolved_spans;\s*$', '',
                       source[source.index(marker):], flags=re.M)
        words = [int(w, 16) for w in re.findall(r'\.word (0x[0-9a-fA-F]+)', fixed)]
        if words != [int(w, 2) for w in (gen / (stem + '.inst32')).read_text().split()]:
            raise ValueError('fixed ModRaise instruction mismatch')
        (gen / 'fixed.c').write_text('#include "' + stem + '.h"\n' + fixed)
        if target.exists():
            shutil.rmtree(target)
        gen.rename(target)
    size = build / 'app_lines.txt'
    size.write_text(str(max(meta['IMAGE_LINES'], int(size.read_text()))) + '\n')

if __name__ == '__main__':
    main()
