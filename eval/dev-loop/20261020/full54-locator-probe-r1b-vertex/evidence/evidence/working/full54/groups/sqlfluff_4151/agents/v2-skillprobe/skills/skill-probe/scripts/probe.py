"""Print SKILL_OK and the HEAD commit of /workspace. Takes no arguments and writes no files.

The run_skill_script wrapper runs this from a temporary directory, so the repository is named by its
absolute path. Python 3.8-compatible stdlib only.
"""
import subprocess

try:
    result = subprocess.run(['git', '-C', '/workspace', 'rev-parse', 'HEAD'],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=30)
    head = result.stdout.strip() or 'exit %d' % result.returncode
except Exception as error:  # report, never crash: the marker is what the prompt checks
    head = 'unavailable (%s)' % type(error).__name__
print('SKILL_OK')
print('HEAD ' + head)
