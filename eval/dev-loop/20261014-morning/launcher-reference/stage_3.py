# Run the unchanged Kaggle bench as a child process, then upload. The cell stays busy until it ends.
Path('/content/run_bench.py').write_text('''
import glob, json, os, shutil, subprocess, sys, threading, time, urllib.request
label = sys.argv[1]
bench_dataset, heldout_dataset = sys.argv[2:4]


def watchdog():
    # Colab A100, 2026-10-11: vLLM froze twice (no new tokens for 10+ minutes with requests running, GPU idle, even
    # /metrics timing out) while the harness waited. On a stall, save py-spy stacks of every vLLM process, once per stall.
    seen, last_gen, last_change, fails, dumped = False, None, time.time(), 0, False
    while True:
        time.sleep(60)
        try:
            body = urllib.request.urlopen('http://127.0.0.1:8000/metrics', timeout=20).read().decode()
            seen, fails = True, 0
            val = lambda name: sum(float(l.split()[-1]) for l in body.splitlines() if l.startswith(name))
            gen, running = val('vllm:generation_tokens_total'), val('vllm:num_requests_running')
            if gen != last_gen or running == 0:
                last_gen, last_change, dumped = gen, time.time(), False
                continue
        except Exception:
            fails += 1
        if not seen or dumped or time.time() - last_change < 180:
            continue
        dumped = True
        out = [time.strftime('%H:%M:%S') + f' stall: no new tokens for {time.time() - last_change:.0f}s, metrics failures {fails}']
        try:
            out.append(subprocess.run('nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader; '
                                      'top -b -n 1 -o %CPU | head -15', shell=True, capture_output=True, text=True,
                                      timeout=60).stdout)
            for pid in subprocess.run(['pgrep', '-f', 'vllm|VLLM'], capture_output=True, text=True).stdout.split():
                r = subprocess.run(['/content/py312/bin/py-spy', 'dump', '--pid', pid], capture_output=True, text=True,
                                   timeout=90)
                out += [f'== pid {pid}', r.stdout[-30000:], r.stderr[-2000:]]
        except Exception as exc:
            out.append(f'dump failed: {exc!r}')
        os.makedirs('/content/working/bench', exist_ok=True)
        with open('/content/working/bench/stall_dumps.txt', 'a') as f:
            f.write(chr(10).join(out) + chr(10))
        # A frozen server never recovers (the 2026-10-11 one spun in the gemma4 tool parser for an hour), so end it: the
        # remaining tasks then fail in seconds instead of 10 minutes each, and the run reaches its upload.
        subprocess.run(['pkill', '-9', '-f', 'vllm.entrypoints'])
        print('WATCHDOG stall dump written; vLLM server killed', flush=True)


threading.Thread(target=watchdog, daemon=True).start()
try:
    # bench_main_gemma.py unchanged except its /kaggle/... roots (bench mode only; Colab's /kaggle/input is read-only).
    bench = '/content/kaggle_input/datasets/' + bench_dataset
    cfg = json.load(open(bench + '/bench_config.json'))
    if cfg.get('task_source', 'competition') == 'heldout':
        code = '/content/kaggle_input/datasets/' + bench_dataset
        os.environ['GEMMA_BENCH_DIR'] = bench
        os.environ['GEMMA_BENCH_CODE_DIR'] = code
        main = code + '/bench_main_gemma.py'
    else:
        main = glob.glob('/content/kaggle_input/**/bench_main_gemma.py', recursive=True)[0]
    src = open(main).read().replace('/kaggle/input', '/content/kaggle_input').replace('/kaggle/working', '/content/working')
    exec(compile(src, main, 'exec'))
finally:
    pass
''')
# Keep this cell busy until the bench ends: Colab idle-kills a runtime whose notebook runs no cell, even on Pro+ and even
# while a background process is working (the 2026-10-10 LoRA pilot lost epoch 2 that way).
import time
assert not Path('/content/working/bench').exists()  # a previous run on this runtime is already uploaded
proc = subprocess.Popen([PY, '-u', '/content/run_bench.py', LABEL, BENCH_DATASET, HELDOUT_DATASET], stdout=open('/content/bench.log', 'w'),
                        stderr=subprocess.STDOUT, start_new_session=True,
                        # Colab's kernel sets PYTHONPATH=/env/python; keep Colab's own packages out of the 3.12 venv.
                        env={k: v for k, v in os.environ.items() if k != 'PYTHONPATH'})
while proc.poll() is None:
    time.sleep(30)
    if time.monotonic()-study_start>110*60:
        import signal
        os.killpg(proc.pid,signal.SIGTERM)
        Path('/content/time-cap.json').write_text(json.dumps({'state':'INCOMPLETE','reason':'110min cell execution guard'}))
        try: proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL)
            proc.wait()
        break
    rows = subprocess.run("grep -c 'resolved=' /content/bench.log", shell=True, capture_output=True, text=True).stdout.strip()
    print(time.strftime('%H:%M'), rows, 'task rows done', flush=True)
print('bench process exit', proc.returncode)
!grep -E "bench done|UPLOAD" /content/bench.log | tail -3