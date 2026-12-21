"""Include the standalone engine in platform wheels built from this checkout."""

import json
from pathlib import Path
import subprocess

from setuptools import Distribution, setup
from setuptools.command.build_py import build_py


class PlatformDistribution(Distribution):
    def has_ext_modules(self):
        return True


class BuildGame(build_py):
    def run(self):
        super().run()
        root = Path(__file__).resolve().parent.parent
        output = subprocess.check_output(
            ["cargo", "build", "--locked", "--release", "--message-format=json-render-diagnostics",
             "-p", "solodeck-bridge", "--bin", "preview"], cwd=root, text=True)
        for message in map(json.loads, output.splitlines()):
            if message.get("executable") and message["target"]["name"] == "preview":
                binary = Path(message["executable"])
                destination = Path(self.build_lib) / "solitaire" / ("solodeck-bridge" + binary.suffix)
                self.copy_file(str(binary), str(destination))
                return
        raise RuntimeError("Cargo did not produce the SoloDeck bridge")


if __name__ == "__main__":
    setup(distclass=PlatformDistribution, cmdclass={"build_py": BuildGame})
