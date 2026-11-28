import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class DistributionTest(unittest.TestCase):
    def test_install_update_remove_preserve_data(self):
        source=Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory(prefix="paypad install ") as temp:
            root=Path(temp)
            data=root/"data"
            launcher=root/"bin/paypad"
            env={**os.environ,"XDG_DATA_HOME":str(data),"XDG_BIN_HOME":str(launcher.parent),
                 "XDG_CONFIG_HOME":str(root/"config")}
            def run(program,*args):
                return subprocess.run([program,*args],cwd=source,env=env,capture_output=True,text=True,check=True)
            run("./install.sh")
            self.assertEqual(run(launcher,"--version").stdout.strip(),"PayPad 1.0.0")
            self.assertIn("--toggle",run(launcher,"--help").stdout)
            retained=data/"paypad/paypad.db"
            retained.write_bytes(b"synthetic retention sentinel")
            run("./install.sh")
            self.assertTrue((data/"applications/paypad.desktop").is_file())
            self.assertIn("--runner",run(launcher,"--help").stdout)
            run(data/"paypad/app/uninstall.sh")
            run("./uninstall.sh")
            self.assertEqual(retained.read_bytes(),b"synthetic retention sentinel")
            self.assertFalse(launcher.is_symlink())
            self.assertFalse((data/"applications/paypad.desktop").is_symlink())
