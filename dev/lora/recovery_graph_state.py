"""Episode-local official graph algorithms over sealed, source-bound assets.

This is a CPU integration primitive, not a collection launcher. Installed
modules and global caches remain untouched. A restored cache is accepted only
after replaying the recorded reads and comparing outputs and cache contents.
"""
import ast
import copy
import functools
import hashlib
import importlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import re
import stat
import threading
from types import ModuleType, SimpleNamespace

import cachetools
import networkx as nx
import numpy as np

from recovery_prepared_runtime import RuntimeStateLost, isolated_function

NAMES = ("get_code_neighbors", "search_similar_code", "get_code_subgraph")
MODULES = ("swegemma.graph.embedding_utils", "swegemma.graph.graph_utils",
           "swegemma.graph.retrieval_utils", "swegemma.tools.graph",
           "swegemma.tools.base", "cachetools", "networkx", "numpy")
SCHEMA = "recovery-graph-state-v1"


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      sort_keys=True, separators=(",", ":")).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source_identities():
    return {"modules": {name: sha(Path(importlib.import_module(name).__file__).read_bytes())
                        for name in MODULES},
            "versions": {name: importlib.metadata.version(name)
                         for name in ("cachetools", "networkx", "numpy")}}


def candidates(directory, repo, commit, extension):
    """Ask the pinned resolver for every candidate by reporting each as absent."""
    from swegemma.graph import embedding_utils
    if not isinstance(directory, str) or not directory.startswith("/") or "\x00" in directory:
        raise ValueError("Explicit absolute graph asset paths are required")
    if os.path.normpath(directory) != directory:
        raise ValueError("Graph asset paths must be normalized")
    if directory.endswith(extension):
        return [directory]
    found = []
    def absent(path):
        found.append(path)
        return False
    path_api = SimpleNamespace(**{name: getattr(os.path, name) for name in dir(os.path)})
    path_api.exists = absent
    resolver = isolated_function(embedding_utils.resolve_local_file_path,
                                  {"os": SimpleNamespace(path=path_api)})
    resolver(directory, repo, extension, base_commit=commit)
    return list(dict.fromkeys(found))


def read_regular(path, max_bytes):
    """Reject symlinks in existing ancestors and files; retain exact absence."""
    path = Path(path)
    for ancestor in [*reversed(path.parents), path]:
        try:
            info = ancestor.lstat()
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("Graph asset symlinks require separate admission")
        if ancestor != path and not stat.S_ISDIR(info.st_mode):
            raise ValueError("Graph asset parent is not a directory")
    if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
        raise ValueError("Unsupported graph asset type or byte size")
    with path.open("rb") as source:
        before = os.fstat(source.fileno())
        data = source.read(max_bytes + 1)
        after = os.fstat(source.fileno())
    if (len(data) > max_bytes or len(data) != before.st_size
            or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            or (info.st_dev, info.st_ino) != (before.st_dev, before.st_ino)):
        raise ValueError("Graph input changed while being captured")
    return data


def frozen(value):
    """Value/order fingerprint; no pickle or arbitrary object deserialization."""
    if value is None or type(value) in (str, bool, int):
        return value
    if isinstance(value, (float, np.floating)):
        return {"float": float(value).hex()}
    if isinstance(value, np.integer):
        return {"integer": int(value)}
    if isinstance(value, np.ndarray):
        if value.dtype.hasobject:
            raise ValueError("Object arrays are unsupported cache state")
        return {"array": str(value.dtype), "shape": list(value.shape),
                "bytes_sha256": sha(value.tobytes(order="C"))}
    if isinstance(value, cachetools.LRUCache):
        # Reading items through __getitem__ would itself change LRU order.
        return {"lru": frozen(vars(value))}
    if isinstance(value, nx.MultiDiGraph):
        return {"graph": frozen(value.graph), "nodes": frozen(list(value.nodes(data=True))),
                "edges": frozen(list(value.edges(keys=True, data=True)))}
    if isinstance(value, dict):
        return {"dict": [[frozen(k), frozen(v)] for k, v in value.items()]}
    if isinstance(value, (list, tuple)):
        return {type(value).__name__: [frozen(v) for v in value]}
    if isinstance(value, bytes):
        return {"bytes": value.hex()}
    raise ValueError("Unsupported cache value: " + type(value).__name__)


def clone_module(name, replacements, transform=None):
    original = importlib.import_module(name)
    module = ModuleType(name)
    module.__dict__.update(__file__=original.__file__, __package__=original.__package__)
    source = Path(original.__file__).read_bytes()
    tree = ast.parse(source, filename=original.__file__)
    if transform:
        tree = transform(tree)
    exec(compile(ast.fix_missing_locations(tree), original.__file__, "exec"), module.__dict__)
    module.__dict__.update(replacements)
    return module


class GraphState:
    def __init__(self, *, repo, base_commit, graph_dir, embeddings_dir,
                 expected_sources, assets=None, max_asset_bytes=64*1024*1024):
        if (not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo)
                or not re.fullmatch(r"[0-9a-f]{40}", base_commit)):
            raise ValueError("Explicit repository and base-commit metadata required")
        if source_identities() != expected_sources:
            raise ValueError("Installed graph dependency identities changed")
        self.repo, self.base_commit = repo, base_commit
        self.graph_dir, self.embeddings_dir = graph_dir, embeddings_dir
        self.sources = copy.deepcopy(expected_sources)
        self.paths = candidates(graph_dir, repo, base_commit, ".json") + candidates(
            embeddings_dir, repo, base_commit, ".npz")
        self.max_asset_bytes = max_asset_bytes
        self.assets = {path: read_regular(path, max_asset_bytes) for path in self.paths} if assets is None else dict(assets)
        if set(self.assets) != set(self.paths):
            raise ValueError("Graph lookup candidate set changed")
        if (any(data is not None and not isinstance(data, bytes) for data in self.assets.values())
                or sum(len(data) for data in self.assets.values() if data is not None) > max_asset_bytes):
            raise ValueError("Graph asset byte cap exceeded")
        self.journal = []
        self.lock = threading.RLock()
        self.sealed = False
        self.restored_manifest_sha256 = None
        self.live_inputs = assets is None
        self._clone_algorithms()

    def _clone_algorithms(self):
        def known(path):
            path = os.fspath(path)
            if path not in self.assets:
                raise RuntimeStateLost("Graph read outside the bound candidate set")
            return path
        def exists(path):
            # is_local_path may inspect the configured directory itself.
            if os.fspath(path) in self.assets:
                return self.assets[os.fspath(path)] is not None
            if os.fspath(path) in (self.graph_dir, self.embeddings_dir):
                return True
            return self.assets[known(path)] is not None
        def bound_open(path, mode="r", encoding=None, **kwargs):
            if mode not in ("r", "rb") or kwargs:
                raise RuntimeStateLost("Only exact read access to graph inputs is supported")
            path = known(path)
            data = self.assets[path]
            if data is None:
                raise FileNotFoundError(2, "No such file or directory", path)
            stream = io.BytesIO(data)
            return stream if mode == "rb" else io.TextIOWrapper(stream, encoding=encoding or "utf-8")
        path_api = SimpleNamespace(**{name: getattr(os.path, name) for name in dir(os.path)})
        path_api.exists = exists
        os_api = SimpleNamespace(**{name: getattr(os, name) for name in dir(os)})
        os_api.path = path_api
        common = {"os": os_api, "open": bound_open}
        self.embedding = clone_module("swegemma.graph.embedding_utils", common)
        self.graph = clone_module("swegemma.graph.graph_utils",
                                  {**common, "embedding_utils": self.embedding})
        self.retrieval = clone_module("swegemma.graph.retrieval_utils",
            {**common, "embedding_utils": self.embedding, "graph_utils": self.graph})
        api = SimpleNamespace(get_graph=self.graph.get_graph, get_neighbor=self.graph.get_neighbor,
            get_induced_subgraph=self.graph.get_induced_subgraph,
            get_similar_nodes=self.retrieval.get_similar_nodes,
            DEFAULT_REPO_GRAPHS_SSTABLE=self.embedding.DEFAULT_REPO_GRAPHS_SSTABLE,
            DEFAULT_FUNC_EMBEDDINGS_SSTABLE=self.embedding.DEFAULT_FUNC_EMBEDDINGS_SSTABLE)
        def local_imports(tree):
            count = 0
            class LocalGraph(ast.NodeTransformer):
                def visit_ImportFrom(self, node):
                    nonlocal count
                    if (node.module == "swegemma" and len(node.names) == 1
                            and node.names[0].name == "graph" and node.names[0].asname == "sg"):
                        count += 1
                        return ast.copy_location(ast.Assign(
                            targets=[ast.Name(id="sg", ctx=ast.Store())],
                            value=ast.Name(id="_recovery_graph", ctx=ast.Load())), node)
                    return node
            tree = LocalGraph().visit(tree)
            if count != 3:
                raise ValueError("Installed graph tool import layout changed")
            return tree
        self.tool_module = clone_module("swegemma.tools.graph", {"_recovery_graph": api}, local_imports)
        self.bodies = {name: getattr(self.tool_module, name).__wrapped__ for name in NAMES}

    def validate_context(self, ctx):
        if (ctx.repo != self.repo or ctx.task.base_commit != self.base_commit
                or str(ctx.graph_dir) != self.graph_dir or str(ctx.embeddings_dir) != self.embeddings_dir):
            raise ValueError("Graph context differs from the sealed inputs")

    def tools(self, ctx):
        from swegemma.tools import base
        self.validate_context(ctx)
        result = {}
        for name in NAMES:
            body = self.bodies[name]
            @functools.wraps(body)
            def recorded(context, *args, _name=name, **kwargs):
                with self.lock:
                    if self.sealed or len(self.journal) >= 36:
                        raise RuntimeStateLost("Graph state sealed or journal allowance exhausted")
                    self.validate_context(context)
                    row = {"name": _name, "args": list(args), "kwargs": kwargs,
                           "max_stdout_chars": self.tool_module._get_max_stdout_chars(context)}
                    row = json.loads(encode(row))
                    output = self.bodies[_name](context, *args, **kwargs)
                    row["output_sha256"] = sha(output.encode())
                    self.journal.append(row)
                    return output
            factory = isolated_function(getattr(self.tool_module, "make_" + name),
                                         {name: base.budget_gated(recorded)})
            result[name] = factory(ctx)
        return result

    def cache_sha256(self):
        state = {
            "embedding": {key: getattr(self.embedding, key) for key in
                          ("_ACTIVE_STATE", "_ACTIVE_REPO", "_CACHE", "_REPO_CACHES")},
            "graph": {key: getattr(self.graph, key) for key in ("_SSTABLE_CACHE", "_GRAPH_CACHE")},
            "retrieval": {key: getattr(self.retrieval, key) for key in
                          ("_SIMILARITY_CACHE", "_PRECOMPUTED_GRAPHS", "_PRECOMPUTED_TEXTS")},
        }
        return sha(encode(frozen(state)))

    def export(self, destination):
        """Persist the complete state once, with absence and cache evidence."""
        destination = Path(destination)
        with self.lock:
            if self.sealed:
                raise ValueError("Graph state is single-capture; no second invitation")
            self.sealed = True
            destination.mkdir(exist_ok=False)
            if self.live_inputs:
                current = {path: read_regular(path, self.max_asset_bytes) for path in self.paths}
                if current != self.assets:
                    raise RuntimeStateLost("Host graph assets changed during the episode")
            files = {}
            for index, path in enumerate(self.paths):
                data = self.assets[path]
                row = {"present": data is not None}
                if data is not None:
                    filename = f"asset-{index:02d}.bin"
                    (destination / filename).write_bytes(data)
                    row.update(file=filename, bytes=len(data), sha256=sha(data))
                files[path] = row
            manifest = {"schema": SCHEMA, "repo": self.repo, "base_commit": self.base_commit,
                "graph_dir": self.graph_dir, "embeddings_dir": self.embeddings_dir,
                "sources": self.sources, "files": files, "journal": copy.deepcopy(self.journal),
                "cache_sha256": self.cache_sha256(), "max_asset_bytes": self.max_asset_bytes,
                "cache_policy": "episode-local cold start; exact recorded-read replay",
                "training_admission": False}
            body = encode(manifest)
            (destination / "manifest.json").write_bytes(body)
            return {"directory": str(destination), "manifest_sha256": sha(body),
                    "graph_calls": len(self.journal), "cache_sha256": manifest["cache_sha256"]}

    @classmethod
    def restore(cls, directory, *, expected_manifest_sha256):
        directory = Path(directory)
        body = read_regular(directory / "manifest.json", 8*1024*1024)
        if body is None or sha(body) != expected_manifest_sha256:
            raise ValueError("Graph manifest identity mismatch")
        manifest = json.loads(body)
        if manifest["schema"] != SCHEMA or len(manifest["journal"]) > 36:
            raise ValueError("Unsupported graph state")
        assets = {}
        for path, row in manifest["files"].items():
            if not row["present"]:
                assets[path] = None
                continue
            if not re.fullmatch(r"asset-[0-9]{2}\.bin", row["file"]):
                raise ValueError("Unexpected graph asset filename")
            data = read_regular(directory / row["file"], manifest["max_asset_bytes"])
            if data is None or len(data) != row["bytes"] or sha(data) != row["sha256"]:
                raise ValueError("Graph asset identity mismatch")
            assets[path] = data
        restored = cls(repo=manifest["repo"], base_commit=manifest["base_commit"],
            graph_dir=manifest["graph_dir"], embeddings_dir=manifest["embeddings_dir"],
            expected_sources=manifest["sources"], assets=assets, max_asset_bytes=manifest["max_asset_bytes"])
        for row in manifest["journal"]:
            if row["name"] not in NAMES:
                raise ValueError("Unknown replay action")
            ctx = SimpleNamespace(repo=restored.repo, task=SimpleNamespace(base_commit=restored.base_commit),
                graph_dir=restored.graph_dir, embeddings_dir=restored.embeddings_dir,
                harness=SimpleNamespace(max_stdout_chars=row["max_stdout_chars"]))
            output = restored.bodies[row["name"]](ctx, *row["args"], **row["kwargs"])
            if sha(output.encode()) != row["output_sha256"]:
                raise RuntimeStateLost("Restored graph observation changed")
        restored.journal = copy.deepcopy(manifest["journal"])
        if restored.cache_sha256() != manifest["cache_sha256"]:
            raise RuntimeStateLost("Restored graph cache differs after replay")
        restored.restored_manifest_sha256 = expected_manifest_sha256
        return restored
