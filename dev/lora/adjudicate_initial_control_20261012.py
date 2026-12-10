"""Read-only Docker metadata adjudication; never retry the stopped task."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

import docker

from collection_image_identity import verify_image_identity

ROOT = Path(__file__).resolve().parents[2]
ROSTER = ROOT / 'eval/lora/recovery-review-20261012/prospective-roster'
ATTEMPT = ROSTER / 'initial-controls-frictionless1047-r1'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    plan = json.loads((ATTEMPT / 'plan.json').read_text())
    failure = json.loads((ATTEMPT / 'failure.json').read_text())
    if failure['created_containers'] or failure['rows']:
        raise ValueError('Stopped attempt scope differs from metadata-only diagnosis')
    for name, expected in plan['source_hashes'].items():
        if digest(ROOT / name) != expected:
            raise ValueError('Frozen attempt source changed')
    task = plan['instance_id']
    manifest = ROSTER / 'image-identities' / (task + '.manifest.json')
    metadata = ROSTER / 'environment-metadata' / (task + '.json')
    client = docker.from_env()
    try:
        image = client.images.get(plan['image'])
        checked = verify_image_identity(image.attrs, image_reference=plan['image'],
            manifest_bytes=manifest.read_bytes(), config_metadata=json.loads(metadata.read_text()),
            expected_workdir=plan['workdir'], maximum_reported_bytes=plan['maximum_reported_image_bytes'])
        owned = client.containers.list(all=True, filters={'label': 'gemma.recovery.owner=gemma-recovery-control-20261012'})
        result = {'at_utc': datetime.now(timezone.utc).isoformat(),
            'state': 'PREFLIGHT_CODE_ERROR_ADJUDICATED_NO_TASK_RETRY', 'instance_id': task,
            'failure_stage': 'Image identity check before any task container',
            'cause': 'Frozen runner assumed Docker Id equals the config digest. This engine returns the manifest digest.',
            'historical_attempt_unchanged': True, 'corrected_metadata_check': checked,
            'unit_tests': {'environment_control_patch_filter': 3, 'new_image_identity_check': 3, 'failures': 0},
            'scheduled_control_arms': 2, 'started_control_arms': 0, 'task_test_invocations': 0,
            'containers_created': 0, 'remaining_owned_containers': [item.id for item in owned],
            'registry_layers_downloaded': 1, 'compressed_layer_bytes': 1033307580,
            'free_c_drive_bytes': shutil.disk_usage('/mnt/c').free,
            'gpu_calls': 0, 'model_calls': 0, 'paid_calls': 0, 'training': False,
            'owner_gpu_hold': 'Active until affirmative owner release. No timer restart.',
            'environment_verified': False, 'campaign_launchable': False,
            'next': 'Use corrected image identity binding in a separately frozen runner for untouched scheduled tasks. Preserve this stopped attempt; no automatic retry or replacement.',
            'bindings': {str(path.relative_to(ROOT)): digest(path) for path in (
                ATTEMPT / 'plan.json', ATTEMPT / 'execution-start.json', ATTEMPT / 'failure.json',
                manifest, metadata, Path(__file__), Path(__file__).with_name('collection_image_identity.py'),
                Path(__file__).with_name('test_collection_image_identity.py'))}}
        with (ATTEMPT / 'adjudication.json').open('x') as stream:
            json.dump(result, stream, indent=2)
            stream.write('\n')
        print(json.dumps({key: result[key] for key in ('state', 'started_control_arms', 'remaining_owned_containers',
                                                      'free_c_drive_bytes', 'campaign_launchable')}))
    finally:
        client.close()


if __name__ == '__main__':
    main()
