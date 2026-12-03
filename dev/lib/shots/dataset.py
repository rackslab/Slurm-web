# Copyright (c) 2026 Rackslab
#
# This file is part of Slurm-web.
#
# SPDX-License-Identifier: MIT

"""Dataset of backend responses recorded from the development environment.

Layout of the dataset directory:

- meta.json: recording time of each scene, timezone, version and identities.
- index.json: one entry per recorded request, with its key, the HTTP status,
  the content type, the scenes that use it and the file of the response body.
- responses/<identity>/<scope>/<url path>[__<hash>].<ext>: response bodies,
  JSON being indented for readable diffs.

Requests are identified by identity (logical user), scope (gateway API or
frontend server), method, normalized path, sorted query and hash of the
canonical request body. Authentication headers, tokens and cookies are never
stored.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl, urlencode

logger = logging.getLogger(__name__)

SCOPE_GATEWAY = "gateway"
# Maximum number of responses of a polled request in sequence
MAX_SEQUENCE = 5
SCOPE_UI = "ui"


@dataclass(frozen=True)
class RequestKey:
    identity: str
    scope: str
    method: str
    path: str
    query: str = ""
    body: str = ""

    @classmethod
    def build(
        cls,
        identity: str,
        scope: str,
        method: str,
        url: str,
        post_data: bytes | None,
    ) -> RequestKey:
        parts = urlsplit(url)
        path = re.sub("/+", "/", parts.path) or "/"
        query = urlencode(sorted(parse_qsl(parts.query, keep_blank_values=True)))
        return cls(identity, scope, method, path, query, body_digest(post_data))

    @property
    def id(self) -> str:
        result = f"{self.identity} {self.scope} {self.method} {self.path}"
        if self.query:
            result += f"?{self.query}"
        if self.body:
            result += f" body:{self.body}"
        return result

    def __str__(self) -> str:
        return self.id


def body_digest(post_data: bytes | None) -> str:
    """Return short hash of request body, JSON bodies being canonicalized so the
    hash does not depend on keys order or spacing."""
    if not post_data:
        return ""
    try:
        data = json.dumps(
            json.loads(post_data), sort_keys=True, separators=(",", ":")
        ).encode()
    except ValueError:
        data = post_data
    return hashlib.sha256(data).hexdigest()[:12]


@dataclass
class Entry:
    key: RequestKey
    status: int
    content_type: str
    file: str
    scenes: list[str] = field(default_factory=list)
    # Files of following distinct responses of polled requests, replayed in
    # order after file.
    sequence: list[str] = field(default_factory=list)

    @property
    def files(self) -> list[str]:
        return [self.file, *self.sequence]

    def to_dict(self) -> dict:
        result = {
            "id": self.key.id,
            **asdict(self.key),
            **{
                "status": self.status,
                "content_type": self.content_type,
                "file": self.file,
                "scenes": sorted(self.scenes),
            },
        }
        if self.sequence:
            result["sequence"] = self.sequence
        return result

    @classmethod
    def from_dict(cls, value: dict) -> Entry:
        key = RequestKey(
            value["identity"],
            value["scope"],
            value["method"],
            value["path"],
            value["query"],
            value["body"],
        )
        return cls(
            key,
            value["status"],
            value["content_type"],
            value["file"],
            list(value["scenes"]),
            list(value.get("sequence", [])),
        )


def extension(content_type: str) -> str:
    mime = content_type.split(";")[0].strip().lower()
    if mime == "application/json":
        return ".json"
    if mime == "text/html":
        return ".html"
    if mime.startswith("text/"):
        return ".txt"
    return ".bin"


def local_timezone() -> str:
    """Return IANA name of the host timezone (ex: Europe/Paris), UTC if it
    cannot be determined."""
    timezone_file = Path("/etc/timezone")
    if timezone_file.exists():
        return timezone_file.read_text().strip()
    localtime = Path("/etc/localtime")
    if localtime.is_symlink():
        target = str(localtime.resolve())
        if "zoneinfo/" in target:
            return target.split("zoneinfo/", 1)[1]
    return "UTC"


class Dataset:
    def __init__(self, root: Path):
        self.root = root
        self.meta: dict = {"scenes": {}, "identities": {}}
        self.entries: dict[str, Entry] = {}
        # Keys stored since the beginning of the scene being recorded
        self._recorded_keys: set[str] = set()
        # Requests and recording time of the scene being recorded, before it is
        # recorded again
        self._previous: tuple[list[str], str | None] = ([], None)
        # Scenes being recorded and keys stored since the beginning of recording
        self._recording: set[str] = set()
        self._session_keys: set[str] = set()

    @property
    def index_path(self) -> Path:
        return self.root / "index.json"

    @property
    def meta_path(self) -> Path:
        return self.root / "meta.json"

    def load(self) -> Dataset:
        if self.meta_path.exists():
            self.meta = json.loads(self.meta_path.read_text())
        if self.index_path.exists():
            for value in json.loads(self.index_path.read_text()):
                entry = Entry.from_dict(value)
                self.entries[entry.key.id] = entry
        return self

    def save(self) -> None:
        """Drop entries used by no scene, then write index and metadata."""
        for key_id in [
            key_id for key_id, entry in self.entries.items() if not entry.scenes
        ]:
            for file in self.entries[key_id].files:
                (self.root / file).unlink(missing_ok=True)
            del self.entries[key_id]
        self._prune_empty_directories()
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path.write_text(
            json.dumps(
                [self.entries[key_id].to_dict() for key_id in sorted(self.entries)],
                indent=2,
            )
            + "\n"
        )
        self.meta_path.write_text(
            json.dumps(self.meta, indent=2, sort_keys=True) + "\n"
        )

    def _prune_empty_directories(self) -> None:
        responses = self.root / "responses"
        if not responses.exists():
            return
        for directory in sorted(
            (path for path in responses.rglob("*") if path.is_dir()),
            key=lambda path: len(path.parts),
            reverse=True,
        ):
            if not any(directory.iterdir()):
                directory.rmdir()

    def keep_scenes(self, scenes: list[str]) -> None:
        """Forget data of scenes which are not in the given list (ex: removed
        scenes). Files are only removed when the dataset is saved."""
        for entry in self.entries.values():
            entry.scenes = [scene for scene in entry.scenes if scene in scenes]
        self.meta["scenes"] = {
            scene: value
            for scene, value in self.meta["scenes"].items()
            if scene in scenes
        }

    # Recording

    def begin_scene(self, scene: str) -> None:
        """Forget previous requests of the scene before recording it again."""
        self._previous = (
            [key_id for key_id, entry in self.entries.items() if scene in entry.scenes],
            self.meta["scenes"].get(scene),
        )
        for entry in self.entries.values():
            if scene in entry.scenes:
                entry.scenes.remove(scene)
        self._recorded_keys = set()
        self.meta["scenes"][scene] = datetime.datetime.now(
            datetime.timezone.utc
        ).isoformat(timespec="seconds")
        self.meta["timezone"] = local_timezone()

    def start_recording(self, scenes: list[str]) -> None:
        self._recording = set(scenes)
        self._session_keys = set()

    def reusable(self, key: RequestKey) -> bool:
        """Return True if the recorded response of the request must be reused
        instead of requesting the backend: it has been recorded since the
        beginning of recording, or it is used by scenes which are not recorded
        again. All scenes then get the same data for the same requests (ex: a
        job listed in a scene is in the jobs list of other scenes)."""
        entry = self.entries.get(key.id)
        if entry is None:
            return False
        return key.id in self._session_keys or any(
            scene not in self._recording for scene in entry.scenes
        )

    def use(self, scene: str, key: RequestKey) -> None:
        """Declare the scene uses the recorded response of the request."""
        entry = self.entries[key.id]
        if scene not in entry.scenes:
            entry.scenes.append(scene)

    def rollback_scene(self, scene: str) -> None:
        """Restore previous data of the scene, after its recording failed.
        Responses already received during the failed recording are kept for
        the requests of the scene, they are valid responses of the backend."""
        key_ids, recorded_at = self._previous
        for entry in self.entries.values():
            if scene in entry.scenes and entry.key.id not in key_ids:
                entry.scenes.remove(scene)
        for key_id in key_ids:
            if key_id in self.entries and scene not in self.entries[key_id].scenes:
                self.entries[key_id].scenes.append(scene)
        if recorded_at is None:
            self.meta["scenes"].pop(scene, None)
        else:
            self.meta["scenes"][scene] = recorded_at

    def store(
        self,
        scene: str,
        key: RequestKey,
        status: int,
        content_type: str,
        body: bytes,
        sequence: bool = False,
    ) -> None:
        """Store response of the request. For requests polled in sequence,
        successive distinct responses received while recording the scene are
        kept in order (up to MAX_SEQUENCE), otherwise the last one replaces the
        previous."""
        if extension(content_type) == ".json":
            try:
                body = (json.dumps(json.loads(body), indent=2) + "\n").encode()
            except ValueError:
                pass
        entry = self.entries.get(key.id)
        if (
            sequence
            and entry is not None
            and key.id in self._recorded_keys
            and entry.status == status
        ):
            if body == (self.root / entry.files[-1]).read_bytes():
                return
            if len(entry.files) >= MAX_SEQUENCE:
                return
            file = self._file(key, content_type, len(entry.files))
            (self.root / file).write_bytes(body)
            entry.sequence.append(file)
        else:
            file = self._file(key, content_type)
            path = self.root / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            if entry is None:
                entry = Entry(key, status, content_type, file)
                self.entries[key.id] = entry
            else:
                for previous in entry.files:
                    if previous != file:
                        (self.root / previous).unlink(missing_ok=True)
                entry.status, entry.content_type, entry.file = (
                    status,
                    content_type,
                    file,
                )
                entry.sequence = []
        self._recorded_keys.add(key.id)
        self._session_keys.add(key.id)
        if scene not in entry.scenes:
            entry.scenes.append(scene)

    def _file(self, key: RequestKey, content_type: str, position: int = 0) -> str:
        path = key.path.strip("/") or "index"
        path = re.sub(r"[^\w./-]", "_", path)
        if key.query or key.body:
            digest = hashlib.sha256(f"{key.query} {key.body}".encode()).hexdigest()
            path += f"__{digest[:10]}"
        if position:
            path += f"__seq{position}"
        return f"responses/{key.identity}/{key.scope}/{path}{extension(content_type)}"

    # Replay

    def lookup(self, key: RequestKey, position: int = 0) -> tuple[Entry, bytes] | None:
        """Return the entry of the request and the response body at the given
        position of its sequence, the last one being repeated."""
        entry = self.entries.get(key.id)
        if entry is None:
            return None
        files = entry.files
        return entry, (self.root / files[min(position, len(files) - 1)]).read_bytes()

    def recorded_at(self, scene: str) -> datetime.datetime:
        try:
            return datetime.datetime.fromisoformat(self.meta["scenes"][scene])
        except KeyError:
            raise LookupError(
                f"Scene {scene} is not recorded in dataset, run record first"
            ) from None
