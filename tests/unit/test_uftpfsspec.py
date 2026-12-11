import unittest
from os import environ

from pyunicore.uftp.fsspec import UFTPFileSystem


class TestUFTPFS(unittest.TestCase):
    def setUp(self):
        pass

    def test_parse_url(self):
        print("*** test_parse_url")
        u1 = "uftp://demouser:test123@localhost:9000/rest/auth/TEST:/data-dir"
        r = UFTPFileSystem._get_kwargs_from_urls(u1)
        self.assertEqual("demouser", r["username"])
        self.assertEqual("test123", r["password"])
        self.assertEqual("/data-dir", r["base_path"])
        self.assertEqual("https://localhost:9000/rest/auth/TEST", r["auth_url"])

        u2 = "uftp://demouser@localhost:9000/rest/auth/TEST:/data-dir?identity=some_file"
        r = UFTPFileSystem._get_kwargs_from_urls(u2)
        self.assertEqual("demouser", r["username"])
        self.assertIsNone(r["password"])
        self.assertEqual("some_file", r["identity"])
        self.assertEqual("/data-dir", r["base_path"])
        self.assertEqual("https://localhost:9000/rest/auth/TEST", r["auth_url"])

        u3 = "uftp://localhost:9000/rest/auth/TEST:/data-dir?token=some_token"
        r = UFTPFileSystem._get_kwargs_from_urls(u3)
        self.assertIsNone(r["username"])
        self.assertIsNone(r["password"])
        self.assertEqual("some_token", r["token"])
        self.assertEqual("/data-dir", r["base_path"])
        self.assertEqual("https://localhost:9000/rest/auth/TEST", r["auth_url"])
        u4 = "uftp://localhost:9000/rest/auth/TEST:/data-dir?token=@tests/unit/token.txt"
        r = UFTPFileSystem._get_kwargs_from_urls(u4)
        self.assertIsNone(r["username"])
        self.assertIsNone(r["password"])
        self.assertEqual("some_token", r["token"])
        self.assertEqual("/data-dir", r["base_path"])
        self.assertEqual("https://localhost:9000/rest/auth/TEST", r["auth_url"])

        environ["MY_VAR"] = "some_token"
        u5 = "uftp://localhost:9000/rest/auth/TEST:/data-dir?token=@@MY_VAR"
        r = UFTPFileSystem._get_kwargs_from_urls(u5)
        self.assertIsNone(r["username"])
        self.assertIsNone(r["password"])
        self.assertEqual("some_token", r["token"])
        self.assertEqual("/data-dir", r["base_path"])
        self.assertEqual("https://localhost:9000/rest/auth/TEST", r["auth_url"])


if __name__ == "__main__":
    unittest.main()
