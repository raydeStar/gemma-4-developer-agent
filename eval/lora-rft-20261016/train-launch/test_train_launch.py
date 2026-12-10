"""CPU tests for the RFT training launch (no GPU, no inference, no Kaggle calls).

    python eval/lora-rft-20261016/train-launch/test_train_launch.py -v

Needs torch + safetensors. Run stage_train_launch.py first; the staging tests check the staged dataset is current.
"""
import ast
import hashlib
import importlib.util
import json
import math
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import torch
from safetensors.torch import save_file

sys.dont_write_bytecode = True  # keep __pycache__ out of the staged dataset folder

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SRC, DS, SEED = HERE / 'src', HERE / 'dataset', HERE / 'results-seed'
CONFIG = ROOT / 'official' / 'model' / 'weights-v2' / 'config.json'
LOCAL_MODEL = CONFIG.parent / 'model.safetensors'
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(ROOT / 'dev' / 'lora'))
import adapter_check  # noqa: E402
import probe_adapter  # noqa: E402
import train_qlora as tq  # noqa: E402
import stage_train_launch as stager  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # not __main__: nothing runs
    return mod


launch = load('rft_launch', DS / 'launch.py')
on_epoch = load('rft_on_epoch', SRC / 'on_epoch.py')
TRAIN_CFG = json.loads((SRC / 'train_config.json').read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def analytic_shapes(config_path=CONFIG):
    """{module: (out, in)} of every language-model linear, from the config alone."""
    t = json.loads(Path(config_path).read_text())['text_config']
    h, inter = t['hidden_size'], t['intermediate_size']
    shapes = {}
    for i, kind in enumerate(t['layer_types']):
        p = f'model.language_model.layers.{i}.'
        if kind == 'full_attention':
            q, kv = t['num_attention_heads'] * t['global_head_dim'], t['num_global_key_value_heads'] * t['global_head_dim']
            projs = {'q_proj': (q, h), 'k_proj': (kv, h), 'o_proj': (h, q)}
        else:
            q, kv = t['num_attention_heads'] * t['head_dim'], t['num_key_value_heads'] * t['head_dim']
            projs = {'q_proj': (q, h), 'k_proj': (kv, h), 'v_proj': (kv, h), 'o_proj': (h, q)}
        for k, v in projs.items():
            shapes[p + 'self_attn.' + k] = v
        for k, v in {'gate_proj': (inter, h), 'up_proj': (inter, h), 'down_proj': (h, inter)}.items():
            shapes[p + 'mlp.' + k] = v
    return shapes


def write_adapter(d, shapes, kv, rank=1, alpha=2, mirror=True, seed=0):
    g = torch.Generator().manual_seed(seed)
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    tensors = {}
    for m, (o, i) in shapes.items():
        tensors[f'base_model.model.{m}.lora_A.weight'] = torch.randn(rank, i, generator=g).to(torch.bfloat16)
        tensors[f'base_model.model.{m}.lora_B.weight'] = torch.randn(o, rank, generator=g).to(torch.bfloat16)
    if mirror:
        for i in kv:
            for ab in ('lora_A', 'lora_B'):
                k = f'{adapter_check.PREFIX}{i}.self_attn.k_proj.{ab}.weight'
                tensors[k.replace('.k_proj.', '.v_proj.')] = tensors[k].clone()
    save_file(tensors, str(d / 'adapter_model.safetensors'), metadata={'format': 'pt'})
    (d / 'adapter_config.json').write_text(json.dumps({'r': rank, 'lora_alpha': alpha, 'target_modules': []}))
    return d


class StagingTests(unittest.TestCase):
    def test_members_cover_and_match_every_file(self):
        members = json.loads((DS / 'members.json').read_text())
        files = {p.name for p in DS.iterdir()}
        self.assertEqual(files, set(members) | {'launch.py', 'members.json', 'dataset-metadata.json'})
        for name, digest in members.items():
            self.assertEqual(sha(DS / name), digest, name)

    def test_hash_chain_boot_launch_members(self):
        boot = (HERE / 'boot_train.py').read_text()
        ast.parse(boot)
        self.assertIn(f"=='{sha(DS / 'launch.py')}'", boot)
        self.assertIn(f"'{stager.LAUNCH_DATASET}','-f','launch.py'", boot)
        self.assertEqual(launch.MEMBERS_SHA256, sha(DS / 'members.json'))
        self.assertEqual(launch.LAUNCH_DATASET, stager.LAUNCH_DATASET)
        src = (SRC / 'launch.py').read_text()
        staged = src.replace("'__LAUNCH_DATASET__'", repr(stager.LAUNCH_DATASET)).replace(
            "'__MEMBERS_SHA256__'", repr(sha(DS / 'members.json')))
        self.assertEqual((DS / 'launch.py').read_text(), staged, 'staged launch.py is stale: rerun the stager')

    def test_staged_copies_are_byte_identical(self):
        for name, src in stager.COPIES.items():
            self.assertEqual(sha(DS / name), sha(src), name)
        gen = json.loads((stager.GEN_STAGE / 'members.json').read_text())
        self.assertEqual(sha(DS / 'setup_install.py'), gen['setup_install.py'])
        self.assertEqual(sha(DS / 'kaggle_image_overrides.txt'), gen['kaggle_image_overrides.txt'])

    def test_datasets_private_and_distinct(self):
        meta = json.loads((DS / 'dataset-metadata.json').read_text())
        seed = json.loads((SEED / 'dataset-metadata.json').read_text())
        self.assertEqual((meta['id'], meta['isPrivate']), (stager.LAUNCH_DATASET, True))
        self.assertEqual((seed['id'], seed['isPrivate']), ('raydestar/gemma-lora-rft-adapters-20261017', True))
        self.assertEqual(launch.RESULTS_DATASET, seed['id'])
        self.assertNotIn(launch.RESULTS_DATASET, ('raydestar/gemma-colab-bench', 'raydestar/gemma-lora-adapters'))
        self.assertEqual(seed['title'], seed['id'].split('/')[1])  # on_epoch.upload writes the same metadata


class ConfigTests(unittest.TestCase):
    def test_requested_hyperparameters(self):
        t = TRAIN_CFG['trainer_args']
        self.assertEqual((t['base'], t['rank'], t['alpha'], t['lr'], t['epochs'], t['grad_accum'], t['warmup'],
                          t['max_len'], t['attention']), ('w4a16', 32, 64, 1e-4, 2, 8, 0.1, 16384, 'banded'))
        self.assertEqual(TRAIN_CFG['vllm']['max_lora_rank'], 128)  # the scorer's setting; >= rank
        self.assertGreaterEqual(TRAIN_CFG['hard_cap_minutes'], TRAIN_CFG['train_cap_minutes'] + 60)

    def test_trainer_parses_launch_argv(self):
        argv = launch.trainer_argv('/py', '/stage', '/model', '/out', TRAIN_CFG, '/py /stage/on_epoch.py {dir} {epoch}')
        self.assertEqual(argv[:3], ['/py', '-u', str(Path('/stage') / 'train_qlora.py')])
        got = {}
        with mock.patch.object(tq, 'train', lambda a: got.setdefault('a', a)), \
                mock.patch.object(sys, 'argv', ['train_qlora.py', *argv[3:]]):
            tq.main()
        a = got['a']
        self.assertEqual((a.base, a.rank, a.alpha, a.lr, a.epochs, a.grad_accum, a.warmup, a.max_len, a.attention),
                         ('w4a16', 32, 64, 1e-4, 2.0, 8, 0.1, 16384, 'banded'))
        self.assertFalse(a.no_mirror_k_eq_v or a.no_4bit)
        self.assertEqual(a.on_epoch.format(dir='/out/epoch1', epoch=1), '/py /stage/on_epoch.py /out/epoch1 1')
        self.assertEqual(a.base_name, 'google/gemma-4-31b-it-qat-w4a16-ct')
        steps = math.ceil(TRAIN_CFG['expect']['train_rows'] * a.epochs / a.grad_accum)
        self.assertEqual((steps, max(1, int(steps * a.warmup))), (92, 9))  # 9 linear warmup steps, then cosine to 0

    def test_trainer_targets_all_language_linears_only(self):
        pat = re.compile(tq.TARGETS)
        for proj in ('q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj'):
            self.assertTrue(pat.fullmatch(f'model.language_model.layers.3.self_attn.{proj}'), proj)
        self.assertFalse(pat.fullmatch('model.vision_tower.encoder.layers.0.self_attn.q_proj.linear'))
        if importlib.util.find_spec('peft'):
            c = tq.lora_config(32, 64)
            self.assertEqual((c.r, c.lora_alpha, c.lora_dropout, c.target_modules), (32, 64, 0.0, tq.TARGETS))

    def test_rows_fit_max_len_and_carry_labels(self):
        for split, n in (('train', 367), ('val', 26)):
            rows = 0
            with open(DS / f'{split}.jsonl', encoding='utf-8') as fh:
                lines = list(fh)
            for line in lines:
                r = json.loads(line)
                self.assertLessEqual(len(r['input_ids']), 16384)  # load_rows would silently skip longer rows
                self.assertEqual(len(r['input_ids']), len(r['labels']))
                self.assertTrue(any(x != -100 for x in r['labels'][1:]))
                rows += 1
            self.assertEqual(rows, n)

    def test_vllm_argv_matches_bench_lora_settings(self):
        argv = launch.vllm_argv('/py', '/model', {'rft_e2': '/a/e2', 'rft_e2_nomirror': '/a/nm'}, TRAIN_CFG['vllm'])
        s = ' '.join(argv)
        for frag in ('--enable-lora', '--max-loras 8', '--max-lora-rank 128', '--max-model-len 32768',
                     '--lora-modules rft_e2=/a/e2 rft_e2_nomirror=/a/nm', '--tool-call-parser gemma4',
                     '--reasoning-parser gemma4', '--served-model-name base', '--dtype bfloat16'):
            self.assertIn(frag, s)

    def test_model_pins(self):
        self.assertEqual(launch.MODEL_FILES['config.json'][1], sha(CONFIG))
        self.assertEqual(len(launch.HF_REVISION), 40)
        self.assertEqual(launch.TRAIN_PINS['transformers'], '5.13.1')
        self.assertEqual(launch.TRAIN_PINS['compressed-tensors'], '0.15.0.1')
        self.assertEqual(launch.TRAIN_PINS['peft'], '0.21.2')
        self.assertIn('peft==0.21.2', launch.TRAIN_EXTRAS)
        overrides = (DS / 'kaggle_image_overrides.txt').read_text()
        self.assertIn('transformers==5.13.1', overrides)  # the serving venv already carries the training pins
        self.assertIn('compressed-tensors==0.15.0.1', overrides)


class GpuTests(unittest.TestCase):
    def test_accepts_80gb(self):
        self.assertEqual(launch.check_gpu('NVIDIA H100 80GB HBM3, 81559\n'), ('NVIDIA H100 80GB HBM3', 81559))
        self.assertEqual(launch.check_gpu('NVIDIA A100-SXM4-80GB, 81920')[1], 81920)
        self.assertEqual(launch.check_gpu('NVIDIA A100-SXM4-80GB, 81920 MiB')[1], 81920)

    def test_refuses_small_or_missing(self):
        for smi in ('NVIDIA A100-SXM4-40GB, 40960', 'NVIDIA L4, 23034', 'Tesla T4, 15360', 'NVIDIA A100 70GB?, 71000'):
            with self.assertRaises(SystemExit) as cm:
                launch.check_gpu(smi)
            self.assertIn('80 GB GPU', str(cm.exception))
        with self.assertRaises(SystemExit):
            launch.check_gpu('\n')

    def test_gpu_check_precedes_downloads(self):
        body = (SRC / 'launch.py').read_text()
        main = body[body.index('def main():'):]
        self.assertLess(main.index('check_gpu(smi)'), main.index("'kaggle', 'datasets', 'download'"))
        self.assertLess(main.index('check_gpu(smi)'), main.index('MARK.write_text'))


class AdapterCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.shapes = analytic_shapes()
        cls.kv = adapter_check.k_eq_v_layers(json.loads(CONFIG.read_text()))
        cls.good = write_adapter(cls.tmp / 'good', cls.shapes, cls.kv)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_expected_counts(self):
        self.assertEqual(self.kv, TRAIN_CFG['expect']['k_eq_v_layers'])
        self.assertEqual(len(self.shapes), 410)
        self.assertEqual(adapter_check.expected_tensor_count(self.shapes, self.kv), 840)
        self.assertEqual(adapter_check.expected_tensor_count(self.shapes, self.kv, mirror=False), 820)

    @unittest.skipUnless(LOCAL_MODEL.exists(), 'local served checkpoint not present')
    def test_shapes_from_the_real_checkpoint_header(self):
        self.assertEqual(adapter_check.base_linear_shapes(CONFIG.parent), self.shapes)

    def test_good_adapter_passes(self):
        rep = adapter_check.verify_adapter(self.good, self.shapes, self.kv, 1, 2)
        self.assertTrue(rep['ok'], rep['errors'])
        self.assertEqual((rep['tensors'], rep['mirrored_layers']), (840, 10))

    def test_wrong_rank_alpha_shape_and_mirror_fail(self):
        rep = adapter_check.verify_adapter(self.good, self.shapes, self.kv, 32, 64)
        self.assertFalse(rep['ok'])
        bad = shutil.copytree(self.good, self.tmp / 'bad_mirror')
        from safetensors import safe_open
        with safe_open(str(bad / 'adapter_model.safetensors'), 'pt') as f:
            t = {k: f.get_tensor(k).clone() for k in f.keys()}  # no live mmap (Windows)
        t[f'{adapter_check.PREFIX}11.self_attn.v_proj.lora_B.weight'] += 1
        save_file(t, str(bad / 'adapter_model.safetensors'))
        rep = adapter_check.verify_adapter(bad, self.shapes, self.kv, 1, 2)
        self.assertFalse(rep['ok'])
        self.assertTrue(any('layer 11' in e for e in rep['errors']))

    def test_trainer_mirror_produces_what_the_check_expects(self):
        d = write_adapter(self.tmp / 'unmirrored', self.shapes, self.kv, mirror=False)
        rep = adapter_check.verify_adapter(d, self.shapes, self.kv, 1, 2)
        self.assertFalse(rep['ok'])
        self.assertTrue(adapter_check.verify_adapter(d, self.shapes, self.kv, 1, 2, mirror=False)['ok'])
        self.assertEqual(tq.mirror_k_eq_v(d / 'adapter_model.safetensors', self.kv), 10)
        rep = adapter_check.verify_adapter(d, self.shapes, self.kv, 1, 2)
        self.assertTrue(rep['ok'], rep['errors'])

    def test_strip_mirror(self):
        n = adapter_check.strip_mirror(self.good, self.tmp / 'nm', self.kv)
        self.assertEqual(n, 820)
        self.assertTrue(adapter_check.verify_adapter(self.tmp / 'nm', self.shapes, self.kv, 1, 2, mirror=False)['ok'])

    def test_on_epoch_copies_verifies_and_uploads(self):
        up = self.tmp / 'up'
        shapes_json = self.tmp / 'shapes.json'
        shapes_json.write_text(json.dumps(self.shapes))
        cfg = self.tmp / 'hook.json'
        cfg.write_text(json.dumps({'base_shapes': str(shapes_json), 'k_eq_v_layers': self.kv, 'rank': 1, 'alpha': 2,
                                   'upload_dir': str(up), 'tag': 'rft_r32',
                                   'results_dataset': 'raydestar/gemma-lora-rft-adapters-20261017'}))
        calls = []
        with mock.patch.dict('os.environ', {'RFT_ON_EPOCH_CFG': str(cfg)}), \
                mock.patch.object(on_epoch, 'upload', lambda *a, **k: calls.append(a) or 0):
            rc = on_epoch.main(str(self.good), '1')
        self.assertEqual(rc, 0)
        self.assertEqual(calls[0][1], 'raydestar/gemma-lora-rft-adapters-20261017')
        for f in ('rft_r32_e1__adapter_config.json', 'rft_r32_e1__adapter_model.safetensors', 'rft_r32_e1__verify.json'):
            self.assertTrue((up / f).exists(), f)
        self.assertTrue(json.loads((up / 'rft_r32_e1__verify.json').read_text())['ok'])


class ProbeTests(unittest.TestCase):
    def test_cases_from_real_val(self):
        lp, greedy = probe_adapter.select_cases(DS / 'val.jsonl')
        self.assertLessEqual(lp['n_tokens'], 8192)
        self.assertEqual(len(lp['label_mask']), lp['n_tokens'] - 1)
        self.assertGreater(sum(lp['label_mask']), 100)
        self.assertEqual(len(greedy), 4)
        self.assertEqual(len({g['task'] for g in greedy}), 4)
        for g in greedy:
            self.assertGreater(len(g['reference_ids']), 0)
            self.assertLess(len(g['prompt_ids']), 16384)

    def test_prompt_logprob_alignment(self):
        ids = [5, 7, 9, 11]
        pl = [None, {'7': {'logprob': -0.1, 'rank': 1}},
              {'9': {'logprob': -2.0, 'rank': 3}, '4': {'logprob': -0.5, 'rank': 1}},
              {'token_id:11': {'logprob': -0.3, 'rank': 1}}]
        lp, top1 = probe_adapter.parse_prompt_logprobs(pl, ids)
        self.assertEqual(lp, [-0.1, -2.0, -0.3])
        self.assertEqual(top1, [7, 4, 11])
        c = probe_adapter.compare([-0.1, -2.1, -0.3], [7, 4, 11], lp, top1, [True, True, False])
        self.assertEqual((c['n'], c['max_abs'], c['top1_agree']), (2, 0.1, 1.0))

    def test_verdict_and_prefix(self):
        mk = lambda x: {'labelled': {'mean_abs': x}}  # noqa: E731
        self.assertEqual(probe_adapter.verdict({'base': mk(.02), 'rft': mk(.03), 'rft_nomirror': mk(.2)}),
                         'MIRROR_CONSISTENT')
        self.assertEqual(probe_adapter.verdict({'base': mk(.02), 'rft': mk(.3), 'rft_nomirror': mk(.3)}),
                         'ADAPTER_MISMATCH')
        self.assertEqual(probe_adapter.verdict({'base': mk(.02)}), 'INCOMPLETE')
        self.assertEqual(probe_adapter.prefix_match([1, 2, 3], [1, 2, 4]), 2)

    def test_log_scan(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'v.log'
            p.write_text('INFO loaded\nWARNING lora: unexpected module v_proj\nWARNING other thing\n')
            self.assertEqual(len(probe_adapter.scan_log(p)), 1)

    def test_serve_mode_end_to_end_with_fake_server(self):
        lp_case, greedy = probe_adapter.select_cases(DS / 'val.jsonl')
        ids = lp_case['input_ids']
        n = len(ids) - 1
        ref = {'case': {'task': lp_case['task']}, 'load': {'ok': True}, 'adapter_effect_hf': {}, 'input_ids': ids,
               'label_mask': lp_case['label_mask'],
               'hf': {'base': {'lp': [-1.0] * n, 'top1': ids[1:]}, 'rft': {'lp': [-0.5] * n, 'top1': ids[1:]}}}
        shift = {'base': -1.01, 'rft_e2': -0.51, 'rft_e2_nomirror': -0.8, 'rft_e1': -0.6}

        def fake_post(url, path, body, timeout=600):
            if body['max_tokens'] == 1:
                pl = [None] + [{str(t): {'logprob': shift[body['model']], 'rank': 1}} for t in body['prompt'][1:]]
                return {'choices': [{'prompt_logprobs': pl}]}, None
            ref_ids = next(g['reference_ids'] for g in greedy if g['prompt_ids'] == body['prompt'])
            toks = ref_ids[:5] if body['model'] != 'base' else [0]
            return {'choices': [{'text': 'x', 'finish_reason': 'length',
                                 'logprobs': {'tokens': [f'token_id:{t}' for t in toks]}}]}, None
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'ref.json').write_text(json.dumps(ref))
            with mock.patch.object(probe_adapter, 'post', fake_post):
                rc = probe_adapter.main(['serve', '--ref', str(Path(d) / 'ref.json'), '--val', str(DS / 'val.jsonl'),
                                         '--models', 'base=base,rft=rft_e2,rft_nomirror=rft_e2_nomirror,rft_e1=rft_e1',
                                         '--out', str(Path(d) / 'probe_report.json')])
            rep = json.loads((Path(d) / 'probe_report.json').read_text())
            self.assertTrue((Path(d) / 'probe_report.md').exists())
        self.assertEqual(rc, 0)
        self.assertEqual(rep['verdict'], 'MIRROR_CONSISTENT')
        self.assertAlmostEqual(rep['vllm_vs_transformers']['rft']['labelled']['mean_abs'], 0.01, places=4)
        self.assertEqual(len(rep['greedy']), 4)
        self.assertEqual(rep['greedy'][0]['rft']['prefix_match_vs_trained'], min(5, rep['greedy'][0]['reference_tokens']))


class BundleTests(unittest.TestCase):
    def test_v5l_rft_is_v5l_bflimits_plus_adapter(self):
        base, rft = ROOT / 'submissions' / 'v5l-bflimits', ROOT / 'submissions' / 'v5l-rft'
        files = lambda d: {p.relative_to(d).as_posix() for p in d.rglob('*') if p.is_file()}  # noqa: E731
        self.assertEqual(files(rft) - files(base), {'DERIVED_FROM.md', 'adapters/rft/PLACEHOLDER.md'})
        self.assertEqual(files(base) - files(rft), set())
        for f in files(base) - {'agent.yaml'}:
            self.assertEqual(sha(base / f), sha(rft / f), f)
        a, b = (base / 'agent.yaml').read_bytes(), (rft / 'agent.yaml').read_bytes()
        self.assertEqual(b.replace(b'adapter: rft\r\n', b''), a)
        self.assertEqual(len(re.findall(rb'(?m)^adapter: rft\r?$', b)), 1)
        gen = ROOT / 'eval' / 'lora-rft-20261016' / 'dataset-v2'
        for f in files(base):  # the generation bundle, byte for byte
            self.assertEqual(sha(base / f), sha(gen / ('v5l-a__' + f.replace('/', '-SLASH-'))), f)


HAVE_STACK = all(importlib.util.find_spec(m) for m in ('transformers', 'peft', 'compressed_tensors'))


@unittest.skipUnless(HAVE_STACK, 'needs transformers >= 5.13, peft, compressed-tensors (WSL stack)')
class ReferenceLoadTests(unittest.TestCase):
    """The probe's transformers side on a tiny checkpoint in the served format: train-style LoRA -> trainer export
    (with mirror) -> fresh base + apply_adapter loads every tensor, flags only the mirror keys, reproduces the logits."""

    def test_export_then_reference_load_round_trip(self):
        from peft import get_peft_model
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / 'ckpt').mkdir()
            tq.write_tiny_w4a16(CONFIG, d / 'ckpt')
            model = tq.load_base(str(d / 'ckpt'), 'w4a16', 'sdpa', None)
            model = get_peft_model(model, tq.lora_config(4, 8))
            torch.manual_seed(3)
            with torch.no_grad():
                for n, p in model.named_parameters():
                    if 'lora_' in n:
                        p.copy_(torch.randn_like(p) * 0.05)
            ids = torch.randint(10, 5000, (1, 40), generator=torch.Generator().manual_seed(4))
            model.eval()
            with torch.no_grad():
                want = model(input_ids=ids).logits
            model.save_pretrained(d / 'adapter')
            kv = tq.k_eq_v_layers(model.config.get_text_config())
            tq.finalize_adapter(d / 'adapter', 'google/gemma-4-31b-it-qat-w4a16-ct', kv)
            fresh = tq.load_base(str(d / 'ckpt'), 'w4a16', 'sdpa', None)
            peft_model, load = probe_adapter.apply_adapter(fresh, d / 'adapter', 4, 8, tq)
            self.assertTrue(load['ok'], load)
            self.assertEqual(load['n_unexpected'], 2 * len(kv))
            peft_model.eval()
            with torch.no_grad():
                got = peft_model(input_ids=ids).logits
                with peft_model.disable_adapter():
                    base = peft_model(input_ids=ids).logits
            self.assertTrue(torch.equal(got, want))
            self.assertGreater((got - base).abs().max().item(), 0)


if __name__ == '__main__':
    unittest.main()
