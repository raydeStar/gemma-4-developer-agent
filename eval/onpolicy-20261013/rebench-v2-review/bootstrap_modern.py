"""New isolated dependency environments, with inherited harness dependencies constrained."""
import importlib.metadata
from pathlib import Path
import sys
import bootstrap

bootstrap.COMMON['setuptools'] = '80.9.0'
path = bootstrap.HERE / 'modern-harness-constraints.txt'
with path.open('x') as out:
    for package in sorted(bootstrap.CORE):
        out.write(package + '==' + importlib.metadata.version(package) + '\n')
original_run = bootstrap.run


def constrained_run(command, log, **kwargs):
    command = list(command)
    if len(command) > 2 and str(command[0]) == str(bootstrap.UV) and command[1:3] == ['pip', 'install']:
        command += ['--constraint', str(path)]
    return original_run(command, log, **kwargs)


bootstrap.run = constrained_run
sys.argv = [sys.argv[0], 'polyfactory', 'RDT']
bootstrap.main()
