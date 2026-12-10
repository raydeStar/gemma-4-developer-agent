"""Bind a pulled image to frozen registry metadata without assuming Docker ID form.

Some engines expose the manifest digest as Id, others the configuration digest.
Both must still match the immutable repository digest, platform and rootfs.
This helper reads metadata only; it never pulls, creates or starts a container.
"""
import hashlib
import json


def verify_image_identity(attrs, *, image_reference, manifest_bytes, config_metadata,
                          expected_workdir, maximum_reported_bytes):
    """Reject a wrong tag, platform, filesystem or unsupported image identity."""
    repository, separator, manifest_digest = image_reference.rpartition('@')
    if not separator or not repository or not manifest_digest.startswith('sha256:'):
        raise ValueError('Immutable repository digest required')
    actual_digest = 'sha256:' + hashlib.sha256(manifest_bytes).hexdigest()
    if actual_digest != manifest_digest:
        raise ValueError('Frozen manifest bytes changed')
    manifest = json.loads(manifest_bytes)
    config_digest = manifest.get('config', {}).get('digest')
    if (manifest.get('schemaVersion') != 2 or not config_digest
            or config_digest != 'sha256:' + config_metadata.get('config_sha256', '')):
        raise ValueError('Configuration metadata binding mismatch')
    image_id = attrs.get('Id')
    if image_id not in (manifest_digest, config_digest):
        raise ValueError('Docker image ID is not a bound manifest or configuration')
    if image_reference not in attrs.get('RepoDigests', []):
        raise ValueError('Immutable repository digest is absent')
    descriptor = attrs.get('Descriptor')
    if descriptor and descriptor.get('digest') != manifest_digest:
        raise ValueError('Docker descriptor differs from bound manifest')
    if image_id == manifest_digest and not descriptor:
        raise ValueError('Manifest-style image ID requires its descriptor')
    if (attrs.get('Os') != 'linux' or attrs.get('Architecture') != 'amd64'
            or config_metadata.get('os') != 'linux'
            or config_metadata.get('architecture') != 'amd64'):
        raise ValueError('Unsupported image platform')
    config = attrs.get('Config') or {}
    if (config.get('WorkingDir') != expected_workdir
            or config_metadata.get('working_dir') != expected_workdir):
        raise ValueError('Image workdir mismatch')
    if config.get('Volumes'):
        raise ValueError('Image declares external volumes')
    rootfs = attrs.get('RootFS') or {}
    expected_layers = config_metadata.get('rootfs_diff_ids')
    if (not expected_layers or rootfs.get('Type') != 'layers'
            or rootfs.get('Layers') != expected_layers):
        raise ValueError('Image root filesystem differs from frozen configuration')
    size = attrs.get('Size')
    if type(size) is not int or size <= 0 or size > maximum_reported_bytes:
        raise ValueError('Reported image size exceeds bound or is unknown')
    return {'state': 'PULLED_IMAGE_METADATA_MATCHES', 'docker_image_id': image_id,
            'image_id_kind': 'manifest' if image_id == manifest_digest else 'configuration',
            'manifest_digest': manifest_digest, 'config_digest': config_digest,
            'rootfs_diff_ids': expected_layers, 'reported_bytes': size,
            'reported_size_is_not_a_physical_disk_bound': True,
            'environment_controls_verified': False}
