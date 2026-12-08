from ftplib import Error
from os import getenv
from urllib.parse import parse_qs
from urllib.parse import urlsplit

import fsspec.implementations.ftp as ftpfs

import pyunicore.credentials as uc_credentials
from pyunicore.uftp.uftp import UFTP


class UFTPFS(ftpfs.FTPFileSystem):
    """A UFTP (UNICORE FTP) Filesystem.

    This extends the fsspec.implementations.ftp.FTPFileSystem
    with UFTP authentication.

    Example: create with auth URL and username/password credentials

    import fsspec

    fs = fsspec.filesystem('uftp',
            auth_url="https://localhost:9000/rest/auth/TEST",
            base_path="/opt/shared-data/",
            username="demouser",
            password="test123")

    """

    def __init__(
        self, auth_url, base_path="/", username=None, password=None, token=None, identity=None
    ):
        """Creates a new UFTP FS instance authenticating using the given URL and credentials"""
        self.uftp = UFTP()
        self.uftp_auth_credentials = uc_credentials.create_credential(
            username, password, token, identity
        )
        self.uftp_auth_url = auth_url
        self.uftp_host, self.uftp_port, self.uftp_password = self.uftp.authenticate(
            self.uftp_auth_credentials, auth_url, base_path
        )
        self.base_path = base_path
        super().__init__(
            self.uftp_host, port=self.uftp_port, username="anonymous", password=self.uftp_password
        )
        self.protocol = "UFTP"

    @classmethod
    def _strip_protocol(cls, path):
        """for UFTP, make paths relative to base_path"""
        return super(ftpfs.FTPFileSystem, cls)._strip_protocol(path).lstrip("/")

    def ls(self, path, detail=True, **kwargs):
        path = self._strip_protocol(path)
        out = []
        if path not in self.dircache:
            try:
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

    def info(self, path, **kwargs):
        _path = self._strip_protocol(path)
        if "/" != _path and len(_path) > 0:
            # the default impl is faster by listing the parent dir
            return super().info(path, **kwargs)
        # for the root dir, use stat() instead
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
                token = getenv(env_name, None)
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
