"""LoRA RFT training on the served W4A16 base, then an adapter serving probe, in one Colab session (2026-10-17).

Pasted boot cell (boot_train.py) downloads this file from the private launch dataset, checks its sha256 and execs it.
Steps: refuse GPUs under 70 GB -> download + verify the launch dataset (members.json pinned below) -> in parallel,
HF google/gemma-4-31B-it-qat-w4a16-ct at a pinned revision (all 8 files sha256-checked) and the competition
wheelhouse -> the bench's own setup_install.py (vLLM 0.19.1 stack, py312 venv) + peft/accelerate for training ->
train_qlora.py --base w4a16 (per-epoch checkpoint, verified + uploaded by on_epoch.py) -> trainer exits (GPU freed)
-> probe_adapter.py ref (transformers) -> vLLM with the adapters as LoRA modules -> probe_adapter.py serve -> final
upload to the private results dataset -> runtime released. No retries of training or probing; a failure is recorded
and uploaded as it stands.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import traceback

LAUNCH_DATASET = 'raydestar/gemma-lora-rft-train-v2-20261021'
MEMBERS_SHA256 = '26be49452deac04cac918ac70c88003027c3ccc03c0afa2d6b47e182e3c5aa42'
RESULTS_DATASET = 'raydestar/gemma-lora-rft-adapters-v2-20261021'
LABEL = 'lora-rft-train-v2-w4a16-r32-20261021'
MIN_GPU_MIB = 70 * 1024
HF_REPO = 'google/gemma-4-31B-it-qat-w4a16-ct'
HF_REVISION = 'ca9d5250d08695be35f2d632b434938b6d4aecfe'  # eval/toolcall-diag/ctproxy-runtime-2026-10-06
MODEL_FILES = {  # name: (bytes, sha256); identical to the Kaggle competition model (hf-checkpoint-comparison.json)
    'config.json': (18711, 'b100d85e571c25b688e82919d819253063a1defb0e6cee3b9b1c1fbad99bd0c2'),
    'model.safetensors': (23265352448, '1b9b1d622a93f02c0d33f98e502f233b5d707443af6ddc464ed0bf5498506c20'),
    'chat_template.jinja': (16934, '94899c0f917d93f6fe81c95744d1e8ddab2d21d39228d2e4aec1fb2a25bff413'),
    'generation_config.json': (208, '70110aa886fa7ee25ce47346d102dd29ca5f967500490b4362fc72068e1db70a'),
    'processor_config.json': (1689, '32bdf45d2ad4cc29a0822ddd157a182de76644f0419a6228d151495256e9813c'),
    'tokenizer.json': (32169626, 'cc8d3a0ce36466ccc1278bf987df5f71db1719b9ca6b4118264f45cb627bfe0f'),
    'tokenizer_config.json': (2741, 'a284d1243b62be31faa9c13e1c28cece940c4abaa7bd9ad87b94f61b40687200'),
    'README.md': (28499, 'b68c4f66b6bbe75f72f54a5aed65ed08a7faf6ca056bdf11beefedf8591adad3'),
}
TRAIN_EXTRAS = ['accelerate==1.15.0', 'peft==0.21.2']  # the versions research/r6 tested; installed --no-deps
TRAIN_PINS = {'transformers': '5.13.1', 'compressed-tensors': '0.15.0.1', 'peft': '0.21.2', 'torch': '2.10.0+cu128'}

K = Path('/content/kaggle_input')
STAGE = K / 'datasets' / LAUNCH_DATASET
MODEL_DIR = Path('/content/model-w4a16')
WORK = Path('/content/rft')
OUT = WORK / 'adapters'
UP = Path('/content/rft-upload')
MARK = Path('/content/rft-train-attempt.json')
RESCUE_MINUTES = 30


def check_gpu(smi_csv):
    """nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits -> (name, MiB) of GPU 0, or SystemExit."""
    rows = [r.split(',') for r in smi_csv.strip().splitlines() if r.strip()]
    if not rows:
        raise SystemExit('No GPU visible. Runtime > Change runtime type > H100 or A100 (80 GB), then rerun.')
    name, mib = rows[0][0].strip(), rows[0][1].strip()
    mib = int(float(mib.split()[0]))
    if mib < MIN_GPU_MIB:
        raise SystemExit(f'Refusing to train on {name} ({mib} MiB). This run needs an 80 GB GPU (H100 80GB or '
                         f'A100-SXM4-80GB): ~51 GiB at max length 16384, and the 40 GB A100 fits only ~8K. '
                         f'Nothing was downloaded or spent beyond this check; switch the runtime type and rerun.')
    return name, mib


def trainer_argv(py, stage, model_dir, out_dir, train_cfg, on_epoch_cmd):
    t = train_cfg['trainer_args']
    argv = [py, '-u', str(Path(stage) / 'train_qlora.py'), '--model', str(model_dir), '--base', t['base'],
            '--config', str(Path(model_dir) / 'config.json'),
            '--train', str(Path(stage) / 'train.jsonl'), '--val', str(Path(stage) / 'val.jsonl'),
            '--out', str(out_dir), '--rank', str(t['rank']), '--alpha', str(t['alpha']), '--lr', str(t['lr']),
            '--epochs', str(t['epochs']), '--grad-accum', str(t['grad_accum']), '--warmup', str(t['warmup']),
            '--max-len', str(t['max_len']), '--attention', t['attention'], '--seed', str(t['seed']),
            '--base-name', t['base_name']]
    if on_epoch_cmd:
        argv += ['--on-epoch', on_epoch_cmd]
    return argv


def vllm_argv(py, model_dir, adapters, v):
    """The bench's VllmServer settings (bench_main_gemma.py) on one GPU, plus an explicit served name and port."""
    return [py, '-m', 'vllm.entrypoints.openai.api_server', '--model', str(model_dir), '--served-model-name', 'base',
            '--host', '127.0.0.1', '--port', str(v['port']), '--max-model-len', str(v['max_model_len']),
            '--dtype', 'bfloat16', '--gpu-memory-utilization', str(v['gpu_memory_utilization']),
            '--enable-lora', '--max-loras', str(v['max_loras']), '--max-lora-rank', str(v['max_lora_rank']),
            '--lora-modules', *[f'{k}={p}' for k, p in adapters.items()],
            '--tool-call-parser', 'gemma4', '--reasoning-parser', 'gemma4', '--enable-auto-tool-choice',
            *v.get('extra_args', [])]


def eta_line(row, steps, val_pass_s):
    done = row['step']
    per = row['elapsed_s'] / max(1, done)
    return {'step': f"{done}/{steps}", 'loss': row['loss'], 'lr': row['lr'], 'mem_gb': row['max_mem_gb'],
            'eta_h': round(((steps - done) * per + val_pass_s) / 3600, 2)}


def sha256_file(path, chunk=1 << 24):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def main():
    from google.colab import runtime
    assert not MARK.exists(), 'Existing attempt: preserve it; do not rerun this cell.'
    start = time.monotonic()
    smi = subprocess.check_output(['nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader,nounits'],
                                  text=True)
    gpu, mib = check_gpu(smi)
    MARK.write_text(json.dumps({'label': LABEL, 'started': time.time(), 'gpu': gpu, 'mib': mib}))
    print('GPU', gpu, mib, 'MiB', flush=True)
    for p in (WORK, UP, Path('/content/working')):
        p.mkdir(parents=True, exist_ok=True)
    status = {'label': LABEL, 'gpu': gpu, 'gpu_mib': mib, 'phases': {}}

    def phase(name, **kw):
        status['phases'][name] = {'at_min': round((time.monotonic() - start) / 60, 1), **kw}
        (WORK / 'status.json').write_text(json.dumps(status, indent=1))
        print('PHASE', name, json.dumps(kw)[:800], flush=True)

    cfg_holder = {}

    def final_upload(note):
        for f in ('train.log', 'status.json', 'ref.json', 'probe_report.json', 'probe_report.md', 'vllm_tail.log',
                  'probe_ref.log', 'probe_serve.log'):
            if (WORK / f).exists():
                shutil.copy2(WORK / f, UP / f'{LABEL}__{f}')
        for f in ('runtime-identity.json', 'pip_freeze.txt'):
            if Path('/content/working', f).exists():
                shutil.copy2(Path('/content/working', f), UP / f'{LABEL}__{f}')
        if (OUT / 'train_log.json').exists():
            shutil.copy2(OUT / 'train_log.json', UP / f"{cfg_holder.get('tag', 'rft')}__train_log.json")
        sys.path.insert(0, str(STAGE))
        import on_epoch
        for attempt in (1, 2):  # an upload transfer retry, not an experiment retry
            if on_epoch.upload(UP, RESULTS_DATASET, f'{LABEL} {note}') == 0:
                return True
            time.sleep(60)
        return False

    def release_cap(minutes):
        time.sleep(minutes * 60)
        print('Hard allocation cap reached: releasing runtime.', flush=True)
        runtime.unassign()

    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'kaggle'], check=True)
        # 2026-10-21: Kaggle 404s the whole-archive download of a fresh dataset version for hours; single files
        # are served at once, so fall back to members.json-driven per-file downloads.
        if subprocess.run(['kaggle', 'datasets', 'download', LAUNCH_DATASET, '-p', str(STAGE), '--unzip',
                           '-q']).returncode or not (STAGE / 'members.json').is_file():
            print('LAUNCH_DOWNLOAD archive unavailable; fetching members one by one', flush=True)

            def fetch_one(name):
                for attempt in range(6):
                    ok = subprocess.run(['kaggle', 'datasets', 'download', LAUNCH_DATASET, '-f', name, '-p',
                                         str(STAGE), '-q', '--force']).returncode == 0
                    if ok and ((STAGE / name).is_file() or (STAGE / (name + '.zip')).is_file()):
                        return
                    time.sleep(min(300, 30 * 2 ** attempt))
                raise RuntimeError('Could not fetch launch member ' + name)

            fetch_one('members.json')
            for member in json.loads((STAGE / 'members.json').read_text()):
                fetch_one(member)
        for z in STAGE.glob('*.zip'):  # Kaggle may serve a large single file zipped
            shutil.unpack_archive(str(z), str(STAGE))
            z.unlink()
        assert hashlib.sha256((STAGE / 'members.json').read_bytes()).hexdigest() == MEMBERS_SHA256, 'members changed'
        for name, digest in json.loads((STAGE / 'members.json').read_text()).items():
            assert sha256_file(STAGE / name) == digest, f'launch member changed: {name}'
        train_cfg = json.loads((STAGE / 'train_config.json').read_text())
        tag = cfg_holder['tag'] = train_cfg['adapter_tag']
        threading.Thread(target=release_cap, args=(train_cfg['hard_cap_minutes'],), daemon=True).start()
        phase('launch_dataset_verified', members=len(json.loads((STAGE / 'members.json').read_text())))

        # Base model download + hashing runs alongside the serving-stack install.
        model_state = {}
        # Colab's own huggingface_hub does the download (system Python); ensured here, before any concurrent pip run.
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'huggingface_hub>=0.30'], check=True)

        def fetch_model():
            try:
                code = ('from huggingface_hub import snapshot_download;'
                        f'snapshot_download({HF_REPO!r}, revision={HF_REVISION!r}, local_dir={str(MODEL_DIR)!r},'
                        f'allow_patterns={sorted(MODEL_FILES)!r})')
                subprocess.run([sys.executable, '-c', code], check=True)
                bad = {}
                for name, (size, digest) in MODEL_FILES.items():
                    p = MODEL_DIR / name
                    got = (p.stat().st_size, sha256_file(p)) if p.exists() else (None, None)
                    if got != (size, digest):
                        bad[name] = got
                model_state['bad'] = bad
            except BaseException as e:
                model_state['error'] = f'{type(e).__name__}: {e}'
        fetcher = threading.Thread(target=fetch_model)
        fetcher.start()

        # The generation bench's install, byte-identical (setup_install.py from dataset-v2), then the training extras.
        sys.path.insert(0, str(STAGE))
        exec(compile(open(STAGE / 'kdl.py').read(), str(STAGE / 'kdl.py'), 'exec'), globals())
        kdl(['datasets', 'download', 'metric/gemma-4-developer-agent-wheelhouse'],  # noqa: F821 (from kdl.py)
            K / 'datasets/metric/gemma-4-developer-agent-wheelhouse')
        import glob as _glob
        g = {'os': os, 'subprocess': subprocess, 'sys': sys, 'Path': Path, 'glob': _glob, 'json': json, 'K': K,
             'BENCH_DATASET': LAUNCH_DATASET, '__name__': 'setup_install'}
        exec(compile((STAGE / 'setup_install.py').read_text(), str(STAGE / 'setup_install.py'), 'exec'), g)
        py = g['PY']
        subprocess.run(['uv', 'pip', 'install', '-q', '--python', py, '--no-deps', *TRAIN_EXTRAS], check=True)
        versions = json.loads(subprocess.check_output([py, '-c', (
            'import json, importlib.metadata as m; print(json.dumps({p: m.version(p) for p in '
            + repr(sorted(TRAIN_PINS)) + '}))')], text=True))
        assert versions == TRAIN_PINS, f'training stack drift: {versions}'
        subprocess.run([py, '-c', 'import peft, accelerate, compressed_tensors, transformers, torch; '
                                  'from peft import get_peft_model, set_peft_model_state_dict'], check=True)
        phase('stack_installed', versions=versions)
        fetcher.join()
        assert not model_state.get('error'), model_state['error']
        assert not model_state['bad'], f'base model files differ from the pinned revision: {model_state["bad"]}'
        phase('base_model_verified', files=len(MODEL_FILES))

        # Base linear shapes (for every export check) and the on-epoch hook settings.
        shapes_path = WORK / 'base_shapes.json'
        kv = json.loads(subprocess.check_output([py, '-c', (
            'import json, sys; sys.path.insert(0, %r); import adapter_check as c; '
            's = c.base_linear_shapes(%r); json.dump(s, open(%r, "w")); '
            'print(json.dumps(c.k_eq_v_layers(json.load(open(%r)))))'
            % (str(STAGE), str(MODEL_DIR), str(shapes_path), str(MODEL_DIR / 'config.json')))], text=True))
        n_linears = len(json.loads(shapes_path.read_text()))
        assert n_linears == train_cfg['expect']['base_linears'] and kv == train_cfg['expect']['k_eq_v_layers'], \
            (n_linears, kv)
        t = train_cfg['trainer_args']
        hook_cfg = WORK / 'on_epoch.json'
        hook_cfg.write_text(json.dumps({'base_shapes': str(shapes_path), 'k_eq_v_layers': kv, 'rank': t['rank'],
                                        'alpha': t['alpha'], 'upload_dir': str(UP), 'tag': tag,
                                        'results_dataset': RESULTS_DATASET,
                                        'copy_files': [str(WORK / 'status.json')]}))
        phase('ready_to_train', base_linears=n_linears, k_eq_v_layers=kv)

        # Training: blocking cell with progress, capped. Colab idle-kills runtimes without a running cell.
        env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
        env.update(PYTORCH_CUDA_ALLOC_CONF='expandable_segments:True', RFT_ON_EPOCH_CFG=str(hook_cfg))
        argv = trainer_argv(py, STAGE, MODEL_DIR, OUT, train_cfg, f'{py} {STAGE / "on_epoch.py"} {{dir}} {{epoch}}')
        steps = -(-train_cfg['expect']['train_rows'] * int(t['epochs']) // t['grad_accum'])
        cap_s = train_cfg['train_cap_minutes'] * 60
        t0 = time.monotonic()
        last = None
        with open(WORK / 'train.log', 'w') as log:
            proc = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, env=env, cwd=str(WORK),
                                    start_new_session=True)
            killed = False
            while proc.poll() is None:
                time.sleep(60)
                text = (WORK / 'train.log').read_text(errors='replace')
                rows = [json.loads(x) for x in text.splitlines() if x.startswith('{"step"')]
                if rows and rows[-1] != last:
                    last = rows[-1]
                    val_left = max(0, 1 + int(t['epochs']) - text.count('val loss'))  # start + one per epoch
                    print('TRAIN', json.dumps(eta_line(last, steps, train_cfg['val_pass_seconds_est'] * val_left)),
                          flush=True)
                if time.monotonic() - t0 > cap_s:
                    os.killpg(proc.pid, 15)
                    try:
                        proc.wait(timeout=60)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, 9)
                        proc.wait()
                    killed = True
                    break
        text = (WORK / 'train.log').read_text(errors='replace')
        packed = [x for x in text.splitlines() if x.startswith('w4a16:')]
        epochs_done = sorted(int(p.name[5:]) for p in OUT.glob('epoch*') if (p / 'adapter_model.safetensors').exists())
        phase('training_ended', returncode=proc.returncode, killed_at_cap=killed, epochs=epochs_done,
              w4a16_line=packed[:1], hours=round((time.monotonic() - t0) / 3600, 2))
        assert epochs_done, 'no epoch checkpoint; nothing to probe'

        # Re-verify every epoch here (the hook's verdict is advisory) before serving anything.
        sys.path.insert(0, str(STAGE))
        verified = {}
        for e in epochs_done:
            rep = json.loads(subprocess.check_output([py, '-c', (
                'import json, sys; sys.path.insert(0, %r); import adapter_check as c; '
                's = {k: tuple(v) for k, v in json.load(open(%r)).items()}; '
                'print(json.dumps(c.verify_adapter(%r, s, %r, %d, %d)))'
                % (str(STAGE), str(shapes_path), str(OUT / f'epoch{e}'), kv, t['rank'], t['alpha']))], text=True))
            verified[e] = rep
        phase('adapters_verified', **{f'epoch{e}': {k: r[k] for k in ('ok', 'tensors', 'mirrored_layers', 'errors')}
                                      for e, r in verified.items()})
        good = [e for e in epochs_done if verified[e]['ok']]
        assert good, 'no adapter passed the export checks; not serving'
        final = good[-1]

        # Probe, part 1: transformers reference (GPU free: the trainer process has exited).
        probe_s = train_cfg['probe_cap_minutes'] * 60
        p0 = time.monotonic()
        nomirror = WORK / f'epoch{final}_nomirror'
        subprocess.run([py, '-c', ('import sys; sys.path.insert(0, %r); import adapter_check as c; '
                                   'print(c.strip_mirror(%r, %r, %r))'
                                   % (str(STAGE), str(OUT / f'epoch{final}'), str(nomirror), kv))], check=True)
        probe_base = [py, '-u', str(STAGE / 'probe_adapter.py')]
        with open(WORK / 'probe_ref.log', 'w') as log:
            r = subprocess.run(probe_base + ['ref', '--stage', str(STAGE), '--model-dir', str(MODEL_DIR),
                                             '--adapter', str(OUT / f'epoch{final}'), '--val', str(STAGE / 'val.jsonl'),
                                             '--rank', str(t['rank']), '--alpha', str(t['alpha']),
                                             '--out', str(WORK / 'ref.json')],
                               stdout=log, stderr=subprocess.STDOUT, env=env, timeout=probe_s)
        phase('probe_ref', returncode=r.returncode)

        # Probe, part 2: vLLM with the adapters (the bench's settings), then the comparison.
        v = train_cfg['vllm']
        adapters = {f'rft_e{e}': str(OUT / f'epoch{e}') for e in good}
        adapters[f'rft_e{final}_nomirror'] = str(nomirror)
        models = f'base=base,rft=rft_e{final},rft_nomirror=rft_e{final}_nomirror'
        models += ''.join(f',rft_e{e}=rft_e{e}' for e in good if e != final)
        vlog = open(WORK / 'vllm.log', 'w')
        server = subprocess.Popen(vllm_argv(py, MODEL_DIR, adapters, v), stdout=vlog, stderr=subprocess.STDOUT,
                                  env=env, start_new_session=True)
        try:
            import urllib.request
            up_ok = False
            while time.monotonic() - p0 < probe_s and server.poll() is None:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{v['port']}/v1/models", timeout=5) as resp:
                        up_ok = b'"base"' in resp.read()
                except Exception:
                    pass
                if up_ok:
                    break
                time.sleep(10)
            phase('vllm_up', ok=up_ok, minutes=round((time.monotonic() - p0) / 60, 1), adapters=sorted(adapters))
            if up_ok:
                with open(WORK / 'probe_serve.log', 'w') as log:
                    r = subprocess.run(probe_base + ['serve', '--base-url', f"http://127.0.0.1:{v['port']}/v1",
                                                     '--ref', str(WORK / 'ref.json'), '--val', str(STAGE / 'val.jsonl'),
                                                     '--models', models, '--vllm-log', str(WORK / 'vllm.log'),
                                                     '--out', str(WORK / 'probe_report.json')],
                                       stdout=log, stderr=subprocess.STDOUT, env=env,
                                       timeout=max(60, probe_s - (time.monotonic() - p0)))
                print((WORK / 'probe_serve.log').read_text(errors='replace')[-4000:], flush=True)
                phase('probe_serve', returncode=r.returncode)
        finally:
            os.killpg(server.pid, 15)
            try:
                server.wait(timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(server.pid, 9)
            vlog.close()
            lines = (WORK / 'vllm.log').read_text(errors='replace').splitlines()
            (WORK / 'vllm_tail.log').write_text('\n'.join(lines[:80] + ['...'] + lines[-300:]))
        phase('done', total_hours=round((time.monotonic() - start) / 3600, 2))
    except BaseException:
        (WORK / 'error.txt').write_text(traceback.format_exc())
        shutil.copy2(WORK / 'error.txt', UP / f'{LABEL}__error.txt')
        raise
    finally:
        try:
            ok = final_upload('final')
            print('FINAL_UPLOAD', 'ok' if ok else 'FAILED: files remain in /content/rft-upload', flush=True)
            if not ok:  # keep the cell busy so the owner can rescue /content/rft-upload from the Files panel
                print(f'Waiting {RESCUE_MINUTES} min before releasing the runtime.', flush=True)
                time.sleep(RESCUE_MINUTES * 60)
        finally:
            print('Training session ended; releasing GPU. Readout happens offline.', flush=True)
            runtime.unassign()


if __name__ == '__main__':
    main()
