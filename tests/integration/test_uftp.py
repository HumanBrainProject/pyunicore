import json
import unittest
from base64 import b64decode

import pyunicore.credentials as uc_credentials
import pyunicore.uftp.uftp as uc_uftp


class TestUFTP(unittest.TestCase):
    def setUp(self):
        pass

    def test_auth_server_helper(self):
        print("test_auth_server_helper")
        credential = uc_credentials.UsernamePassword("demouser", "test123")
        base_url = "https://localhost:9000/rest/auth/TEST"
        a = uc_uftp.AuthServer(credential, base_url)
        t = a.issue_auth_token(300)
        show_token_details(t)

    def test_uftp_base(self):
        print("test_uftp_base")
        credential = uc_credentials.UsernamePassword("demouser", "test123")
        base_url = "https://localhost:9000/rest/auth/TEST"
        uftp = uc_uftp.UFTP()
        uftp.connect(credential, base_url, "/tmp/")
        print(f"Connected to '{uftp.ftp.welcome}' current dir: {uftp.ftp.pwd()}")

        print("... listdir()")
        self.assertTrue(len(uftp.listdir(".")) >= 0)

        print("... stat()")
        st = uftp.stat(".")
        self.assertTrue(st["st_size"] > 0)
        print(st)

        uftp.close()


def show_token_details(token: str):
    _p = token.split(".")[1]
    _p += "=" * (-len(_p) % 4)  # padding
    payload = json.loads(b64decode(_p))
    sub = payload["sub"]
    uid = payload.get("uid")
    if uid:
        sub = f"{sub} (uid={uid})"
    print(f"Subject:      {sub}")
    print(f"Lifetime (s): {payload['exp']-payload['iat']}")
    print(f"Issued by:    {payload['iss']}")
    print(f"Valid for:    {payload.get('aud', '<unlimited>')}")
    print(f"Renewable:    {payload.get('renewable', 'no')}")


if __name__ == "__main__":
    unittest.main()
