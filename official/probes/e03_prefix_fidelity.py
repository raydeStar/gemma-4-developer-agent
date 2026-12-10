"""Offline E03e receipt analysis; vocabulary only, zero neural inference."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess

from e03_schema_render_probe import ROOT, QUALIFIED, sha
from gguf_speed_trial import save

SPECIMEN = ROOT / 'runs/e03e-route-grammar-20260926T025356715314Z'


def display_difference(rendered, displayed):
    cleaned = re.sub(r' ([?!.,])', r'\1', rendered)
    return {'removed_spaces_before_punctuation': len(rendered) - len(cleaned),
            'bos_plus_punctuation_cleanup_matches': '<bos>' + cleaned == displayed,
            'rendered_cr_count': rendered.count('\r'), 'displayed_cr_count': displayed.count('\r')}


def main():
    qualified = json.loads(QUALIFIED.read_text(encoding='utf-8'))
    model = Path(qualified['command'][qualified['command'].index('-m') + 1])
    tokenizer = Path(qualified['command'][0]).with_name('llama-tokenize.exe')
    if sha(model) != qualified['provenance']['assets'][0]['sha256']:
        raise RuntimeError('Pinned vocabulary/model identity changed')
    rendered = json.loads((SPECIMEN / 'render.json').read_bytes())['prompt']
    raw = json.loads((SPECIMEN / '1-chat-seed17-response.json').read_bytes())['__verbose']
    output = ROOT / 'runs' / ('e03-prefix-fidelity-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    output.mkdir()
    (output / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    version = subprocess.run([str(tokenizer), '--version'], capture_output=True, timeout=15,
                             creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    version_text = (version.stdout + version.stderr).decode('utf-8', errors='replace')
    if '11146' not in version_text or '7fe450e19' not in version_text:
        raise RuntimeError('Tokenizer build identity failed')
    receipt = {'status': 'offline-only', 'neural_inference': False,
        'tokenizer_sha256': sha(tokenizer), 'tokenizer_version': version_text,
        'model_sha256': sha(model), 'source_sha256': sha(Path(__file__)),
        'specimen_sha256': {name: sha(SPECIMEN / name) for name in (
            'render.json', '1-chat-seed17-response.json', 'prefix-gate.json', 'prompt-tokens.json')},
        **display_difference(rendered, raw['prompt'])}
    tokens = {}
    for label, prompt, add_bos in (('template', rendered, True), ('diagnostic-display', raw['prompt'], False)):
        # Binary-file input avoids Windows stdin newline conversion. No escaping,
        # cleanup, added newline or reconstruction: the specimen keeps its shoes.
        input_path = output / f'{label}-input.utf8'
        input_path.write_bytes(prompt.encode('utf-8'))
        command = [str(tokenizer), '-m', str(model), '-f', str(input_path),
                   '--ids', '--no-escape', '--offline', '-ngl', '0']
        if not add_bos:
            command.append('--no-bos')
        response = subprocess.run(command, capture_output=True, timeout=60,
                                  creationflags=subprocess.CREATE_NO_WINDOW, check=True)
        (output / f'{label}-stderr.log').write_bytes(response.stderr)
        tokens[label] = json.loads(response.stdout)
        save(output / f'{label}-tokens.json', tokens[label])
        receipt[f'{label}_count'] = len(tokens[label])
        receipt[f'{label}_input_sha256'] = sha(input_path)
    captured_display_tokens = json.loads((SPECIMEN / 'prompt-tokens.json').read_bytes())
    receipt.update(template_count_matches_chat=len(tokens['template']) == raw['tokens_evaluated'],
                   offline_display_ids_match_http=tokens['diagnostic-display'] == captured_display_tokens,
                   template_differs_from_display=tokens['template'] != tokens['diagnostic-display'])
    save(output / 'receipt.json', receipt)
    print(f'Offline prefix receipts: {output}; no neural incantations invoked.', flush=True)
    print(json.dumps(receipt, indent=2), flush=True)
    if not all(receipt[key] for key in ('template_count_matches_chat', 'offline_display_ids_match_http',
                                        'template_differs_from_display', 'bos_plus_punctuation_cleanup_matches')):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
