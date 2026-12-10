"""Run once through the active notebook's control channel after owner authorization."""
assert proc.pid == 9144 and proc.poll() is None, 'Original benchmark is no longer running'
assert '_day_cap_process_proxy' not in globals(), 'Continuation already armed'


class _DayCapProcessProxy:
    def __init__(self, original):
        self.current = original
        self.phase = 'original'

    @property
    def pid(self):
        return self.current.pid

    @property
    def returncode(self):
        return self.current.returncode

    def wait(self, timeout=None):
        return self.current.wait(timeout=timeout)

    def poll(self):
        code = self.current.poll()
        if code is None:
            return None
        if self.phase == 'original' and code == 0:
            self.phase = 'continuation'
            self.current = subprocess.Popen(
                [PY, '-u', '/content/continue_colab_cap.py'],
                stdout=open('/content/working/bench/cap-continuation-console.log', 'x'),
                stderr=subprocess.STDOUT, start_new_session=True,
                env={key: value for key, value in os.environ.items() if key != 'PYTHONPATH'})
            Path('/content/working/bench/cap-continuation-launched.json').write_text(
                json.dumps({'pid': self.current.pid, 'started': time.time(), 'original_returncode': code}))
            return None
        return code


_day_cap_process_proxy = _DayCapProcessProxy(proc)
proc = _day_cap_process_proxy
Path('/content/working/bench/cap-continuation-armed.json').write_text(json.dumps({
    'armed': time.time(), 'original_pid': proc.pid,
    'scope': 'Only complete allocation-skipped task pairs, after original process exits cleanly.',
    'soft_minutes': 320, 'hard_minutes': 330, 'automatic_failure_retry': False}, indent=2))
