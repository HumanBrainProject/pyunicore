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
            base_path="/opt/shared-data/",
            username="demouser",
            password="test123",
        )
        with fs.open("./foo.txt", "w") as f:
            f.write("this is a test")
        with fs.open("./foo.txt", "r") as f:
            x = f.read()
            print(x)
            self.assertTrue(str(x) == "this is a test")
        fs.rm("./foo.txt")


if __name__ == "__main__":
    unittest.main()
