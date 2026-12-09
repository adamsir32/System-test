#!/usr/bin/env python3
"""Check collected ST status and complete DDR snapshots.
No receipts or file hashes. The board exit code and stage completion are required.
"""
import argparse
from pathlib import Path
import re
import sys
ROOT=Path(__file__).resolve().parents[1]
CASES={'st09_02_ckks_q43':[], 'st09_01_ckks_modraise':['ckks-modraise'], 'group_08':['psi','pir-stage0','pir-stage1'],
       'st08_01_psi_small':['psi'], 'st08_02_pir_small':['pir-stage0','pir-stage1'],
       'group_08_medium':['psi-medium','pir-medium-stage0','pir-medium-stage1'],
       'st08_03_psi_medium':['psi-medium'], 'st08_04_pir_medium':['pir-medium-stage0','pir-medium-stage1']}

def verify(directory,binary):
    if (directory/'board.exit').read_text().strip()!='0':
        raise ValueError('board ST failed; keep DDR files for diagnosis')
    log=(directory/'board.log').read_text(errors='replace')
    if '[SOFTWARE MOCK]' in log:
        raise ValueError('software mock is not physical HPU acceptance')
    cases = {'st09_02_ckks_q43':('09_02_ckks_q43',), 'st09_01_ckks_modraise': ('09_01_ckks_modraise',), 'group_08': ('08_01_psi_small', '08_02_pir_small'),
             'st08_01_psi_small': ('08_01_psi_small',),
             'st08_02_pir_small': ('08_02_pir_small',),
             'group_08_medium': ('08_03_psi_medium','08_04_pir_medium'),
             'st08_03_psi_medium': ('08_03_psi_medium',),
             'st08_04_pir_medium': ('08_04_pir_medium',)}
    for case in cases[binary]:
        pattern = r'^\[DUAL\]\[hart=0\] \[PASS\] both_harts_checked=1 case=' + re.escape(case) + r'\s*$'
        if not re.search(pattern, log, re.MULTILINE):
            raise ValueError('missing dual-hart PASS: ' + case)
    if binary=='st09_02_ckks_q43':
        for lane in range(2):
            path=directory/f'q43-lane{lane}.u32.bin'
            if path.stat().st_size!=2*24*65536*4:
                raise ValueError('incomplete Q24 ciphertext: '+path.name)
    for stage in CASES[binary]:
        tag={'ckks-modraise':'ckks-modraise','psi':'psi','pir-stage0':'stage0','pir-stage1':'stage1','psi-medium':'psi-medium',
             'pir-medium-stage0':'stage0-medium','pir-medium-stage1':'stage1-medium'}[stage]
        header=(ROOT/'build/imported'/tag/'layout.h').read_text()
        size=int(re.search(r'#define IMAGE_LINES (\d+)U',header)[1])*256
        for lane in range(2):
            marker=f'[SNAPSHOT] stage={stage} lane={lane} completed=1 result=0'
            if marker not in log: raise ValueError('missing successful stage: '+stage+f' lane{lane}')
            image=directory/f'{stage}-lane{lane}.u32.bin'
            if image.stat().st_size!=size: raise ValueError('incomplete DDR: '+image.name)
    print('[ACCEPT][PASS] board Golden and memory checks; actual hardware routing remains a board prerequisite')

def main():
    p=argparse.ArgumentParser();p.add_argument('results',type=Path)
    p.add_argument('--binary',choices=CASES,default='group_08');a=p.parse_args()
    try: verify(a.results,a.binary)
    except Exception as e:
        print('[ACCEPT][FAIL] '+str(e),file=sys.stderr);return 1
    return 0
if __name__=='__main__': sys.exit(main())
