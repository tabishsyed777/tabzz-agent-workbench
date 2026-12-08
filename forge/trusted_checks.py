"""Trusted standalone unittest harness. Input is JSON data, never Python source."""

import io
import json
import sys
import unittest


def run(checks):
    class DocumentCase(unittest.TestCase):
        def __init__(self, item):
            super().__init__()
            self.item = item

        def shortDescription(self):
            return self.item["file"]

        def runTest(self):
            self.assertTrue(self.item["present"], "Required JSON file missing")
            self.assertEqual(self.item["actual"], self.item["expected"])

    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(
        unittest.TestSuite(DocumentCase(v) for v in checks)
    )
    return {
        "executed": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "log": stream.getvalue(),
        "tracebacks": [trace for _, trace in result.failures + result.errors],
        "passed": result.wasSuccessful() and result.testsRun > 0,
    }


if __name__ == "__main__":
    print(json.dumps(run(json.load(sys.stdin))))
