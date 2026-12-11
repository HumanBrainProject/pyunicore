import os
import uuid
from ftplib import Error
from ftplib import error_perm
from threading import RLock
from typing import Any
from urllib.parse import parse_qs
from urllib.parse import urlsplit

from fsspec.spec import AbstractBufferedFile
from fsspec.spec import AbstractFileSystem
from fsspec.utils import infer_storage_options
from fsspec.utils import isfilelike

import pyunicore.credentials as uc_credentials
from pyunicore.uftp.uftp import UFTP


class UFTPFileSystem(AbstractFileSystem):
    """A filesystem over UFTP

    based on fsspec's FTP implementation (fsspec.implementations.ftp.FTPFileSystem)
    with a few changes required for UFTP

    Example: create with auth URL and username/password credentials

    import fsspec

    fs = fsspec.filesystem('uftp',
            auth_url="https://localhost:9000/rest/auth/TEST",
            base_path="/opt/shared-data/",
            username="demouser",
            password="test123")

    """

    root_marker = "/"
    cachable = False
    protocol = "UFTP"

    def __init__(
        self,
        auth_url,
        base_path="/",
        username=None,
        password=None,
        token=None,
        identity=None,
        # some more args from fsspec's ftp impl:
        block_size=None,
        tempdir=None,
        timeout=30,
        encoding="utf-8",
    ):
        """
        auth_url: str
            Authentication server endpoint, e.g. https://uftp.eu/rest/auth/SERVERNAME
        base_path: str
            base directory
        username: str or None
            Auth username
        username: str or None
            Auth password
        username: str or None
            Auth token
        username: str or None
            SSH private key file
        block_size: int or None
            If given, the read-ahead or write buffer size.
        tempdir: str
            Directory on remote to put temporary files when in a transaction
        timeout: int
            Timeout of the ftp connection in seconds
        encoding: str
            Encoding to use for directories and filenames in FTP connection
        """
        super().__init__(use_listings_cache=False, skip_instance_cache=True)
        self.uftp = UFTP()
        self.uftp_auth_credentials = uc_credentials.create_credential(
            username, password, token, identity
        )
        self.uftp_auth_url = auth_url
        self.uftp_host, self.uftp_port, self.uftp_password = self.uftp.authenticate(
            self.uftp_auth_credentials, auth_url, base_path
        )
        self.base_path = base_path
        self.tempdir = tempdir or "/tmp"
        self.timeout = timeout
        self.encoding = encoding
        if block_size is not None:
            self.blocksize = block_size
        else:
            self.blocksize = 2**16
        self.uftp.open_uftp_session(self.uftp_host, self.uftp_port, self.uftp_password)
        self.ftp = self.uftp.ftp
        self._lock = RLock()

    @classmethod
    def _strip_protocol(cls, path):
        x: str = "/" + infer_storage_options(path)["path"].lstrip("/").rstrip("/")
        return x.lstrip("/")

    @staticmethod
    def _get_kwargs_from_urls(u):
        tokens = urlsplit(u)
        loc = tokens.netloc
        username = None
        password = None
        auth_url = None
        base_path = None
        token = None
        identity = None

        if "@" in loc:
            up, loc = loc.split("@", 1)
            if ":" in up:
                username, password = up.split(":", 1)
            else:
                username = up
        loc = loc + tokens.path
        tok = loc.split("/rest/")
        auth_url = "https://" + tok[0]
        tok2 = tok[1].split(":")
        auth_url = auth_url + "/rest/" + tok2[0]
        base_path = tok2[1] if len(tok) > 1 else "/"

        if len(tokens.query) > 0:
            items = parse_qs(tokens.query)
            if items.get("token", None):
                token = items.get("token")[0]
            if items.get("identity", None):
                identity = items.get("identity")[0]
        if token:
            if token.startswith("@@"):
                env_name = token[2:]
                token = os.getenv(env_name, None)
            elif token.startswith("@"):
                file_name = token[1:]
                with open(file_name) as f:
                    token = f.read().strip()

        return {
            "auth_url": auth_url,
            "base_path": base_path,
            "username": username,
            "password": password,
            "token": token,
            "identity": identity,
        }

    def ls(self, path, detail=True, **kwargs):
        path = self._strip_protocol(path)
        print(f"ls {path}")
        out = []
        if path not in self.dircache:
            try:
                with self._lock:
                    out = [x for x in self.ftp.mlsd(path)]
                for fn, details in out:
                    details["name"] = fn if path in ["", "/"] else (path + "/" + fn.lstrip("/"))
                    if details["type"] == "file":
                        details["size"] = int(details["size"])
                    else:
                        details["size"] = 0
                    if details["type"] == "dir":
                        details["type"] = "directory"
                self.dircache[path] = out
            except Error:
                try:
                    info = self.info(path)
                    if info["type"] == "file":
                        out = [(path, info)]
                except (Error, IndexError) as exc:
                    raise FileNotFoundError(path) from exc
        files = self.dircache.get(path, out)
        if not detail:
            return sorted([fn for fn, details in files])
        return [details for fn, details in files]

    def _get_info_from_parent(self, path, **kwargs):
        # implement with direct method
        path = self._strip_protocol(path)
        if path == "/":
            # special case, since this dir has no real entry
            return {"name": "/", "size": 0, "type": "directory"}
        files = self.ls(self._parent(path).lstrip("/"), True)
        try:
            out = next(f for f in files if f["name"] == path)
        except StopIteration as exc:
            raise FileNotFoundError(path) from exc
        return out

    def info(self, path, **kwargs):
        _path = self._strip_protocol(path)
        print(f"info {path}")
        if "/" != _path and len(_path) > 0:
            return self._get_info_from_parent(path, **kwargs)
        # for the root dir, use stat() instead
        with self._lock:
            self.ftp.putline("MLST %s" % _path)
            lines = self.ftp.getmultiline().split("\n")
        if len(lines) != 3 or not lines[0].startswith("250"):
            raise FileNotFoundError(path)
        infos = lines[1].strip().split(" ")[0].split(";")
        out = {}
        for x in infos:
            tok = x.split("=")
            if len(tok) != 2:
                continue
            out[tok[0]] = tok[1]
        out["name"] = path
        if out["type"] == "file":
            out["size"] = int(out["size"])
        else:
            out["size"] = 0
        if out["type"] == "dir":
            out["type"] = "directory"
        return out

    def get_file(self, rpath, lpath, **kwargs):
        if self.isdir(rpath):
            if not os.path.exists(lpath):
                os.mkdir(lpath)
            return
        if isfilelike(lpath):
            outfile = lpath
        else:
            outfile = open(lpath, "wb")

        def cb(x):
            outfile.write(x)

        with self._lock:
            self.ftp.retrbinary(
                f"RETR {rpath}",
                blocksize=self.blocksize,
                callback=cb,
            )
        if not isfilelike(lpath):
            outfile.close()

    def cat_file(self, path, start=None, end=None, **kwargs):
        if end is not None:
            return super().cat_file(path, start, end, **kwargs)
        out = []

        def cb(x):
            out.append(x)

        try:
            with self._lock:
                self.ftp.retrbinary(
                    f"RETR {path}",
                    blocksize=self.blocksize,
                    rest=start,
                    callback=cb,
                )
        except (Error, error_perm) as orig_exc:
            raise FileNotFoundError(path) from orig_exc
        return b"".join(out)

    def _open(
        self,
        path,
        mode="rb",
        block_size=None,
        cache_options=None,
        autocommit=True,
        **kwargs,
    ):
        path = self._strip_protocol(path)
        block_size = block_size or self.blocksize
        return UFTPFile(
            self,
            path,
            mode=mode,
            block_size=block_size,
            tempdir=self.tempdir,
            autocommit=autocommit,
            cache_options=cache_options,
        )

    def _rm(self, path):
        path = self._strip_protocol(path)
        self.ftp.delete(path)
        self.invalidate_cache(self._parent(path))

    def rm(self, path, recursive=False, maxdepth=None):
        paths = self.expand_path(path, recursive=recursive, maxdepth=maxdepth)
        for p in reversed(paths):
            if self.isfile(p):
                self.rm_file(p)
            else:
                self.rmdir(p)

    def mkdir(self, path: str, create_parents: bool = True, **kwargs: Any) -> None:
        path = self._strip_protocol(path)
        parent = self._parent(path)
        if parent != self.root_marker and not self.exists(parent) and create_parents:
            self.mkdir(parent, create_parents=create_parents)

        with self._lock:
            self.ftp.mkd(path)
        self.invalidate_cache(self._parent(path))

    def makedirs(self, path: str, exist_ok: bool = False) -> None:
        path = self._strip_protocol(path)
        if self.exists(path):
            # NB: "/" does not "exist" as it has no directory entry
            if not exist_ok:
                raise FileExistsError(f"{path} exists without `exist_ok`")
            # exists_ok=True -> no-op
        else:
            self.mkdir(path, create_parents=True)

    def rmdir(self, path):
        path = self._strip_protocol(path)
        with self._lock:
            self.ftp.rmd(path)
        self.invalidate_cache(self._parent(path))

    def mv(self, path1, path2, **kwargs):
        path1 = self._strip_protocol(path1)
        path2 = self._strip_protocol(path2)
        with self._lock:
            self.ftp.rename(path1, path2)
        self.invalidate_cache(self._parent(path1))
        self.invalidate_cache(self._parent(path2))

    def __del__(self):
        self.ftp.close()

    def invalidate_cache(self, path=None):
        if path is None:
            self.dircache.clear()
        else:
            self.dircache.pop(path, None)
        super().invalidate_cache(path)


class UFTPFile(AbstractBufferedFile):
    """Interact with a remote FTP file with read/write buffering"""

    def __init__(
        self,
        fs: UFTPFileSystem,
        path,
        mode="rb",
        block_size="default",
        autocommit=True,
        cache_type="readahead",
        cache_options=None,
        **kwargs,
    ):
        super().__init__(
            fs,
            path,
            mode=mode,
            block_size=block_size,
            autocommit=autocommit,
            cache_type=cache_type,
            cache_options=cache_options,
            **kwargs,
        )
        if not autocommit:
            self.target = self.path
            self.path = "/".join([kwargs["tempdir"], str(uuid.uuid4())])

    def commit(self):
        self.fs.mv(self.path, self.target)

    def discard(self):
        self.fs.rm(self.path)

    def _fetch_range(self, start, end):
        """Get bytes between given byte limits

        uses the RANG command to specify the requested range

        """
        out = []
        total = [0]

        def callback(x):
            total[0] += len(x)
            if total[0] > end - start:
                out.append(x[: (end - start) - total[0]])
            else:
                out.append(x)

        with self.fs._lock:
            self.fs.ftp.sendcmd(f"RANG {start} {end}")
            self.fs.ftp.retrbinary(
                f"RETR {self.path}",
                blocksize=self.blocksize,
                rest=start,
                callback=callback,
            )
        return b"".join(out)

    def _upload_chunk(self, final=False):
        size = self.buffer.tell()
        self.buffer.seek(0)
        with self.fs._lock:
            self.fs.ftp.sendcmd(f"RANG {self.offset} {self.offset+size}")
            self.fs.ftp.storbinary(f"STOR {self.path}", self.buffer, blocksize=self.blocksize)
        return True
