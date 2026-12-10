"""POSIX workspace snapshots for recovery collection; no model or provider client.

The caller must stop model/tool execution and attest quiescence separately. These
checks prove stable supported workspace contents, not a frozen process image,
provider token stream, dependency installation, or a complete agent request.
"""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import tarfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, indent=2)+'\n').encode()


def write_new(path, data):
    with Path(path).open('xb') as stream:
        stream.write(data)


def safe_relative(name):
    path = PurePosixPath(name)
    if (not name or '\\' in name or '\x00' in name or path.is_absolute()
            or '..' in path.parts or str(path) != name):
        raise ValueError('Unsupported relative path')
    return path


def safe_link(name, target):
    safe_relative(name)
    if not target or '\\' in target or '\x00' in target or PurePosixPath(target).is_absolute():
        raise ValueError('Absolute or unsupported symlink target')
    combined = os.path.normpath(str(PurePosixPath(name).parent / target))
    if combined == '..' or combined.startswith('../'):
        raise ValueError('Symlink escapes the workspace')


def inventory(workspace, *, max_bytes, max_files):
    """Include dotfiles, ignored/untracked files, modes, times and link topology."""
    if os.name != 'posix':
        raise RuntimeError('Use the POSIX task runtime; Windows metadata is not interchangeable.')
    root = Path(workspace)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Workspace must be a real directory')
    rows, inodes, links, byte_count = [], {}, Counter(), 0

    def visit(path, name):
        nonlocal byte_count
        if len(rows) >= max_files:
            raise ValueError('Workspace file-count cap exceeded')
        if name != '.':
            safe_relative(name)
        info = path.lstat()
        mode = stat.S_IMODE(info.st_mode)
        if mode & 0o7000:
            raise ValueError('Special permission bits are unsupported')
        row = {'path': name, 'mode': mode, 'mtime_ns': info.st_mtime_ns}
        if stat.S_ISDIR(info.st_mode):
            row['kind'] = 'directory'
            rows.append(row)
            for child in sorted(path.iterdir(), key=lambda p: p.name):
                visit(child, child.relative_to(root).as_posix())
        elif stat.S_ISLNK(info.st_mode):
            target = os.readlink(path)
            safe_link(name, target)
            row.update(kind='symlink', target=target)
            rows.append(row)
        elif stat.S_ISREG(info.st_mode):
            inode = (info.st_dev, info.st_ino)
            links[inode] += 1
            byte_count += info.st_size
            if byte_count > max_bytes:
                raise ValueError('Workspace byte cap exceeded')
            row.update(size=info.st_size, sha256=file_digest(path))
            if inode in inodes:
                row.update(kind='hardlink', target=inodes[inode][0])
            else:
                inodes[inode] = (name, info.st_nlink)
                row['kind'] = 'file'
            rows.append(row)
        else:
            raise ValueError('Socket, FIFO or device cannot enter a workspace capsule')

    visit(root, '.')
    if any(links[inode] != nlink for inode, (_, nlink) in inodes.items()):
        raise ValueError('Hardlink outside workspace is unsupported')
    return rows


def _write_archive(workspace, archive_path, rows):
    with tarfile.open(archive_path, 'x', format=tarfile.PAX_FORMAT) as archive:
        for row in rows:
            if row['path'] == '.':
                continue
            item = tarfile.TarInfo(row['path'])
            item.mode = row['mode']
            item.mtime = row['mtime_ns'] // 1_000_000_000
            kind = row['kind']
            if kind == 'directory':
                item.type = tarfile.DIRTYPE
            elif kind == 'symlink':
                item.type, item.linkname = tarfile.SYMTYPE, row['target']
            elif kind == 'hardlink':
                item.type, item.linkname = tarfile.LNKTYPE, row['target']
            elif kind == 'file':
                item.type, item.size = tarfile.REGTYPE, row['size']
            else:
                raise ValueError('Unknown inventory kind')
            if kind == 'file':
                path = Path(workspace)/row['path']
                if path.is_symlink():
                    raise ValueError('File changed into a symlink during capture')
                with path.open('rb') as stream:
                    archive.addfile(item, stream)
            else:
                archive.addfile(item)


def _check_archive(path, rows):
    """Validate all members before restoring anything; never use extractall."""
    expected = {r['path']: r for r in rows if r['path'] != '.'}
    seen = set()
    with tarfile.open(path, 'r:') as archive:
        for item in archive:
            safe_relative(item.name)
            if item.name in seen or item.name not in expected:
                raise ValueError('Duplicate or unexpected archive member')
            seen.add(item.name)
            row = expected[item.name]
            kinds = {'file': item.isreg, 'directory': item.isdir,
                     'symlink': item.issym, 'hardlink': item.islnk}
            if not kinds.get(row['kind'], lambda: False)() or item.mode != row['mode']:
                raise ValueError('Archive type or mode mismatch')
            if row['kind'] == 'file':
                if item.size != row['size']:
                    raise ValueError('Archive size mismatch')
                with archive.extractfile(item) as stream:
                    actual = hashlib.file_digest(stream, 'sha256').hexdigest()
                if actual != row['sha256']:
                    raise ValueError('Archive contents changed during capture')
            elif row['kind'] in ('hardlink', 'symlink'):
                if item.linkname != row['target']:
                    raise ValueError('Archive link target mismatch')
                if row['kind'] == 'symlink':
                    safe_link(item.name, item.linkname)
                else:
                    safe_relative(item.linkname)
                    target = expected.get(item.linkname, {})
                    if (target.get('kind') != 'file' or target.get('sha256') != row['sha256']
                            or target.get('size') != row['size']):
                        raise ValueError('Invalid hardlink binding')
    if seen != set(expected):
        raise ValueError('Archive member missing')


def capture(workspace, destination, *, request_body, response_body, conversation_body,
            bindings, quiescence_receipt, max_bytes=536_870_912, max_files=100_000,
            extra_bodies=None):
    """Save exact supplied bodies and a stable workspace; publish manifest last.

Bodies are provider/adapter data supplied by the caller, not HTTP headers. The
module does not infer that a response body contains raw generated token IDs.
"""
    if Path(workspace).is_symlink():
        raise ValueError('Workspace must be a real directory')
    root, dest = Path(workspace).resolve(), Path(destination).resolve(strict=False)
    if dest == root or dest.is_relative_to(root) or root.is_relative_to(dest):
        raise ValueError('Capsule must be outside the workspace')
    if any(not isinstance(b, bytes) for b in (request_body, response_body, conversation_body)):
        raise TypeError('Capture bodies must be bytes; serialization must happen at the actual boundary')
    if not isinstance(bindings, dict) or not isinstance(quiescence_receipt, dict):
        raise TypeError('Bindings and caller quiescence evidence must be structured')
    dest.mkdir(parents=True, exist_ok=False)
    try:
        before = inventory(root, max_bytes=max_bytes, max_files=max_files)
        bodies = {'request-body.bin': request_body, 'response-body.bin': response_body,
                  'conversation.bin': conversation_body, 'bindings.json': encode(bindings),
                  'quiescence.json': encode(quiescence_receipt)}
        for name,body in (extra_bodies or {}).items():
            safe_relative(name)
            if '/' in name or name in bodies or name in ('manifest.json','workspace.tar','failure.json'):
                raise ValueError('Extra body name collides with capsule structure')
            if not isinstance(body,bytes):
                raise TypeError('Extra capture bodies must be bytes')
            bodies[name]=body
        for name, body in bodies.items():
            write_new(dest/name, body)
        archive = dest/'workspace.tar'
        _write_archive(root, archive, before)
        _check_archive(archive, before)
        after = inventory(root, max_bytes=max_bytes, max_files=max_files)
        if before != after:
            raise ValueError('Workspace changed during capture')
        manifest = {'schema': 'recovery-workspace-capsule-v1',
                    'at_utc': datetime.now(timezone.utc).isoformat(),
                    'state': 'STABLE_WORKSPACE_AND_SUPPLIED_BODIES_CAPTURED',
                    'files': {p.name: {'sha256': file_digest(p), 'bytes': p.stat().st_size}
                              for p in sorted(dest.iterdir())},
                    'inventory': before, 'max_bytes': max_bytes, 'max_files': max_files,
                    'source_workspace': str(root),
                    'quiescence_independently_verified_by_this_module': False,
                    'raw_generation_tokens_verified_by_this_module': False,
                    'environment_outside_workspace_captured': False,
                    'training_admission': False,
                    'supported_metadata': ['content', 'relative_symlinks', 'internal_hardlinks', 'mode', 'mtime_ns'],
                    'unsupported_metadata': ['owner_identity', 'ACL', 'extended_attributes', 'open_process_state']}
        write_new(dest/'manifest.json', encode(manifest))
        return {'manifest_sha256': file_digest(dest/'manifest.json'), 'state': manifest['state']}
    except Exception as exc:
        write_new(dest/'failure.json', encode({'state': 'CAPTURE_REJECTED', 'reason': str(exc),
                                              'exception_type': type(exc).__name__}))
        raise


def capture_wire_boundary(workspace, destination, *, record, bindings, quiescence_receipt):
    """Bind the transport's retained hashes before creating a self-contained capsule."""
    wire=record['wire_capture']
    if wire.get('next_request_sent') is not False:
        raise ValueError('Recovery boundary must precede the next provider request')
    bodies={}
    for prefix in ('request','previous_request','previous_response'):
        body=Path(wire[prefix+'_path']).read_bytes()
        if digest(body)!=wire[prefix+'_sha256']:
            raise ValueError('Transport evidence changed before workspace capture')
        bodies[prefix]=body
    return capture(workspace,destination,request_body=bodies['request'],
        response_body=bodies['previous_response'],conversation_body=encode(record['request']['contents']),
        bindings={'caller':bindings,'boundary':record,
                  'request_representation':'UNSENT_SERIALIZED_PROVIDER_REQUEST',
                  'response_representation':'PREVIOUS_PROVIDER_RESPONSE_WITH_REPORTED_TOKEN_IDS'},
        quiescence_receipt=quiescence_receipt,
        extra_bodies={'previous-request-body.bin':bodies['previous_request']})


def restore(capsule, destination, *, expected_manifest_sha256):
    """Restore into a NEW directory after checking a separately retained digest."""
    if os.name != 'posix':
        raise RuntimeError('Restore requires a POSIX task runtime')
    if Path(destination).is_symlink():
        raise FileExistsError('Refusing a symlink restore destination')
    source, dest = Path(capsule).resolve(), Path(destination).resolve(strict=False)
    if dest.exists() or dest.is_symlink():
        raise FileExistsError('Refusing to overwrite a workspace; the old state keeps its chair.')
    if dest == source or dest.is_relative_to(source) or source.is_relative_to(dest):
        raise ValueError('Restore directory overlaps the capsule')
    if file_digest(source/'manifest.json') != expected_manifest_sha256:
        raise ValueError('Capsule manifest digest mismatch')
    manifest = json.loads((source/'manifest.json').read_bytes())
    if manifest['schema'] != 'recovery-workspace-capsule-v1':
        raise ValueError('Unknown capsule schema')
    for name, expected in manifest['files'].items():
        safe_relative(name)
        path = source/name
        if path.is_symlink() or path.stat().st_size != expected['bytes'] or file_digest(path) != expected['sha256']:
            raise ValueError('Capsule file digest mismatch')
    rows = manifest['inventory']
    _check_archive(source/'workspace.tar', rows)
    dest.mkdir(parents=True, exist_ok=False)
    try:
        for row in rows:
            if row['kind'] == 'directory' and row['path'] != '.':
                (dest/row['path']).mkdir()
        with tarfile.open(source/'workspace.tar', 'r:') as archive:
            for item in archive:
                if item.isreg():
                    path = dest/item.name
                    with archive.extractfile(item) as reader, path.open('xb') as writer:
                        while chunk := reader.read(1_048_576):
                            writer.write(chunk)
        for row in rows:
            path = dest/row['path']
            if row['kind'] == 'hardlink':
                os.link(dest/row['target'], path)
            elif row['kind'] == 'symlink':
                os.symlink(row['target'], path)
        for row in reversed(rows):
            path = dest/row['path']
            if row['kind'] != 'symlink':
                os.chmod(path, row['mode'])
            os.utime(path, ns=(row['mtime_ns'], row['mtime_ns']), follow_symlinks=False)
        actual = inventory(dest, max_bytes=manifest['max_bytes'], max_files=manifest['max_files'])
        if actual != rows:
            raise ValueError('Restored workspace does not match the capsule')
        return {'state': 'SUPPORTED_WORKSPACE_STATE_RESTORED',
                'manifest_sha256': expected_manifest_sha256,
                'request_body': (source/'request-body.bin').read_bytes(),
                'response_body': (source/'response-body.bin').read_bytes(),
                'conversation_body': (source/'conversation.bin').read_bytes()}
    except Exception as exc:
        # Preserve failed restoration for diagnosis; never erase or retry it here.
        write_new(dest.parent/(dest.name+'.restore-failure.json'),
                  encode({'state': 'RESTORE_REJECTED', 'reason': str(exc)}))
        raise
