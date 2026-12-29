from contextlib import redirect_stderr
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / 'deploy/receive.py'


class ReceiverTests(unittest.TestCase):
    def test_key_cannot_execute_shell_commands(self):
        for command in ('', 'sh', 'cat /etc/shadow', 'deploy',
                        'deploy aaaa bbbb', 'status; id', 'status\nid'):
            with self.subTest(command=command):
                result = subprocess.run([sys.executable, str(SCRIPT)],
                                        env={**os.environ, 'SSH_ORIGINAL_COMMAND': command},
                                        input=b'', capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b'only permits deploy and status', result.stderr)

    def test_failed_initial_deploy_reports_no_rollback_target(self):
        spec = importlib.util.spec_from_file_location("receiver", SCRIPT)
        receiver = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(receiver)
        commit = "a" * 40
        upload = b"release archive"
        checksum = hashlib.sha256(upload).hexdigest()
        stderr = io.StringIO()
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "incoming").mkdir()
            site = Path(root) / "nginx"
            site.write_text("server {\n    server_name n4ml.example; # managed by Certbot\n}\n")
            with (
                patch.object(receiver, "ROOT", Path(root)),
                patch.object(receiver, "NGINX_SITE", site),
                patch.object(receiver, "MAX_UPLOAD", len(upload)),
                patch.dict(os.environ, SSH_ORIGINAL_COMMAND=f"deploy {commit} {checksum}"),
                patch.object(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(upload))),
                patch.object(receiver.subprocess, "run", side_effect=[
                    subprocess.CompletedProcess("install", 0),
                    subprocess.CompletedProcess("check-live", 1),
                ]) as run,
                redirect_stderr(stderr),
            ):
                with self.assertRaisesRegex(ValueError, "Live verification failed"):
                    receiver.main()

        self.assertIn("No previous release to roll back to", stderr.getvalue())
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args.args[0][1:], ["http://127.0.0.1", commit, "n4ml.example"])
