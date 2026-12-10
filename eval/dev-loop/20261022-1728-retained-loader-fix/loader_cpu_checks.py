"""Verify the installed backend, split workaround, and frozen dispatch without inference."""
import hashlib
import json
from pathlib import Path
import py_compile
import struct
import subprocess
import zipfile
from common import OUT, ROOT, load, save, sha


def block_count(path):
    with path.open('rb') as f:
        def unpack(fmt):
            return struct.unpack('<'+fmt, f.read(struct.calcsize('<'+fmt)))[0]
        def string():
            return f.read(unpack('Q')).decode('utf-8')
        def value(kind):
            formats = {0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}
            if kind == 8:
                return string()
            if kind == 9:
                typ, count = unpack('I'), unpack('Q')
                for _ in range(count):
                    value(typ)
                return None
            return unpack(formats[kind])
        assert f.read(4) == b'GGUF' and unpack('I') == 3
        unpack('Q')
        count = unpack('Q')
        for _ in range(count):
            key = string()
            result = value(unpack('I'))
            if key.endswith('.block_count'):
                return result
    raise AssertionError('No model block count')


def main():
    runtime = load(ROOT/'eval/dev-loop/20261022-1640-retained-control/local-runtime.json')
    verified = {}
    for rel, digest in runtime['files'].items():
        assert sha(ROOT/rel) == digest, rel
        verified[rel] = digest
    packaged = {}
    provenance = load(ROOT/'official/gguf-standin/provenance.json')
    for asset in provenance['assets']:
        if not asset['path'].endswith('.zip'):
            continue
        archive = Path(asset['path'])
        assert sha(archive) == asset['sha256']
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                if info.is_dir() or not info.filename.endswith(('.exe','.dll')):
                    continue
                name = Path(info.filename).name
                h = hashlib.sha256()
                with z.open(info) as f:
                    for chunk in iter(lambda: f.read(8*1024*1024), b''):
                        h.update(chunk)
                packaged[name] = h.hexdigest()
    backend = Path(runtime['command'][0]).parent
    for path in backend.iterdir():
        if path.suffix not in ('.exe','.dll'):
            continue
        assert path.name in packaged, path.name
        digest = sha(path)
        assert digest == packaged[path.name], path.name
        verified[path.relative_to(ROOT).as_posix()] = digest
    old_dependencies = load(ROOT/'eval/dev-loop/20261022-1640-retained-control/dependency-snapshot.json')['files']
    assert all(sha(ROOT/rel) == digest for rel,digest in old_dependencies.items())
    target = block_count(ROOT/'official/gguf-standin/gemma-4-31B_q4_0-it.gguf')+1
    draft = block_count(ROOT/'official/gguf-standin/qat-assistant-q4_0.gguf')+1
    assert (target,draft) == (61,5), (target,draft)
    model_source = (OUT/'upstream-source/src_llama-model.cpp').read_text(encoding='utf-8')
    speculative = (OUT/'upstream-source/common_speculative.cpp').read_text(encoding='utf-8')
    inherited = speculative.split('common_params common_base_params_to_speculative',1)[1].split('return result;',1)[0]
    assert 'splits[i] /= split_sum;' in model_source and 'devices.at(layer_gpu)' in model_source
    assert 'common_params result = params;' in inherited and 'tensor_split' not in inherited
    assert '"--tensor-split"' in (OUT/'upstream-source/common_arg.cpp').read_text(encoding='utf-8')
    probe = '/mnt/c/'+str(OUT/'loader_probe')[3:].replace('\\','/')
    result = subprocess.run(['wsl.exe','-d','Ubuntu-22.04','--exec',probe],check=True,capture_output=True,text=True)
    proof = json.loads(result.stdout)
    assert proof['ready'] and proof['healthy_placement_comparisons'] == 264
    for path in OUT.glob('*.py'):
        py_compile.compile(str(path), doraise=True)
    plan = load(OUT/'continuation.json')
    assert plan['fix_flags'] == ['--tensor-split','1','-lv','4']
    assert plan['schedule'] == ['retained'] and plan['max_agent_episodes'] == plan['max_server_launches'] == 1
    save(OUT/'loader-cpu-checks.json', {'ready':True, 'inference_calls':0, 'backend_files_verified_against_release_archives':len(verified),
        'verified_backend_files':verified, 'dependencies_match_failed_attempt':True,
        'target_gpu_layers':target,'draft_gpu_layers':draft, 'probe':proof,
        'source_inheritance_verified':True, 'note':'CPU algorithm reproduction, not an actual loader crash replay; old failure cause is inferred.'})
    freeze = {p.relative_to(ROOT).as_posix():sha(p) for p in OUT.rglob('*')
              if p.is_file() and '__pycache__' not in p.parts}
    freeze['tools/trace_edit_detector.py'] = sha(ROOT/'tools/trace_edit_detector.py')
    save(OUT/'code-freeze.json', freeze)
    print(json.dumps({'ready':True, 'verified_backend_files':len(verified), 'expected_gpu_layers':[target,draft], 'cpu_probe':proof}))
    print('The same engine, with a less excitable loading clerk.')


if __name__ == '__main__':
    main()
