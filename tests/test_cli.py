"""Quote verification at the noticecheck command line."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from noticecheck.cli import main


class CommandLine(unittest.TestCase):
    def test_llm_quotes_must_match_file_line_endings(self):
        quote = "Each application must include\r\na current resume."
        exact = {"item": "resume", "quote": quote}
        changed = {"item": "resume", "quote": quote.replace("\r\n", "\n")}
        reply = {"deadlines": [], "eligibility": [], "deliverables": [exact, changed], "conflicts": []}
        output = StringIO()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "notice.txt"
            path.write_bytes(quote.encode("utf-8"))
            with (
                patch.object(sys, "argv", ["noticecheck", "check", "--llm", str(path)]),
                patch("noticecheck.claude.read_notice", return_value=reply) as read,
                redirect_stdout(output),
            ):
                main()
        result = json.loads(output.getvalue())
        self.assertEqual(result["deliverables"], [exact])
        self.assertEqual(result["dropped"], 1)
        read.assert_called_once_with(quote)
