import unittest

import fsspec


class TestUFTP(unittest.TestCase):
    def setUp(self):
        pass

    def test_fsspec(self):
        print("test_fsspec")
        fs = fsspec.filesystem(
            "uftp",
            auth_url="https://localhost:9000/rest/auth/TEST",
            base_path="/tmp",
            username="demouser",
            password="test123",
        )
        self.assertIsNotNone(fs)
        print(fs.info("/"))
        self.assertTrue(len(fs.ls("")) > 0)


if __name__ == "__main__":
    unittest.main()
