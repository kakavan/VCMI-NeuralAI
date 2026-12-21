import unittest
from rng_settings027 import read_config, enable_rng

class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.template={"logging":{"loggers":[{"domain":"global","level":"info"},{"domain":"rng","level":"error"}]}}
    def test_existing(self):
        local={"logging":{"loggers":[{"level":"warn","domain":"rng"},{"domain":"ai","level":"error"}]},"server":{"x":1}}
        result=enable_rng(local,self.template)
        self.assertEqual(result["logging"]["loggers"][0]["level"],"trace")
        self.assertEqual(result["logging"]["loggers"][1],local["logging"]["loggers"][1])
        self.assertEqual(result["server"],local["server"])
        self.assertEqual(local["logging"]["loggers"][0]["level"],"warn")
    def test_missing_logging(self):
        result=enable_rng({"server":{"x":1}},self.template)
        self.assertEqual(result["logging"]["loggers"],[{"domain":"global","level":"info"},{"domain":"rng","level":"trace"}])
        self.assertEqual(self.template["logging"]["loggers"][1]["level"],"error")
    def test_missing_rng(self):
        result=enable_rng({"logging":{"loggers":[{"domain":"ai","level":"warn"}]}},self.template)
        self.assertEqual(result["logging"]["loggers"][-1],{"domain":"rng","level":"trace"})
    def test_duplicates(self):
        with self.assertRaises(ValueError):
            enable_rng({"logging":{"loggers":[{"domain":"rng"},{"domain":"rng"}]}},self.template)
    def test_comments(self):
        self.assertEqual(read_config('{"url":"http://test", // comment\n "x": /* comment */ 1}'),{"url":"http://test","x":1})
    def test_invalid(self):
        with self.assertRaises(ValueError):
            enable_rng({"logging":{"loggers":"wrong"}},self.template)

if __name__=="__main__":
    unittest.main()
