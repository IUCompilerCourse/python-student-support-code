# Links each hand-written program tests/asm/<arch>/<name>.s with runtime.c,
# runs it on <name>.in and compares its output with <name>.golden, using
# the commands of the test harness (utils.link_and_run_commands).
#
#   python3 tests/asm/run.py [riscv] [arm]
import os
import shlex
import subprocess
import sys
import tempfile

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(here)))
from utils import link_and_run_commands

failed = 0
for arch in sys.argv[1:] or ['riscv', 'arm']:
    (link, run) = link_and_run_commands(arch)
    arch_dir = os.path.join(here, arch)
    for name in sorted(f[:-2] for f in os.listdir(arch_dir) if f.endswith('.s')):
        root = os.path.join(arch_dir, name)
        with tempfile.TemporaryDirectory() as tmp, open(root + '.in') as stdin:
            try:
                subprocess.run(link.format(shlex.quote(root + '.s')), shell=True,
                               cwd=tmp, check=True, timeout=60)
                output = subprocess.run(run, shell=True, cwd=tmp, stdin=stdin,
                                        capture_output=True, text=True,
                                        timeout=60).stdout
            except subprocess.SubprocessError as e:
                output = str(e)
        with open(root + '.golden') as golden:
            expected = golden.read()
        ok = output.split() == expected.split()
        failed += not ok
        print(arch, name, 'passed' if ok else 'failed: ' + repr(output))
sys.exit(1 if failed else 0)
