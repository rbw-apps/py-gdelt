"""Verify an installed wheel and its sdist against the release checkout."""

import argparse
import json
import tarfile
import tomllib
from email.parser import BytesHeaderParser
from importlib.metadata import distribution
from pathlib import Path

import py_gdelt


def check_versions(root: Path, tag: str | None = None) -> str:
    """Require one version across the checkout, installation and optional Git tag."""
    project = tomllib.loads((root / "pyproject.toml").read_text())["project"]
    version: str = project["version"]
    manifest = json.loads((root / ".release-please-manifest.json").read_text())
    packages = tomllib.loads((root / "uv.lock").read_text())["package"]
    (locked,) = (p for p in packages if p["source"].get("editable") == ".")
    if project["name"] != "gdelt-py" or locked["name"] != "gdelt-py":
        message = "Expected gdelt-py as the project and lockfile root"
        raise ValueError(message)
    versions = {
        "release-please manifest": manifest["."],
        "uv.lock": locked["version"],
        "installed gdelt-py": distribution("gdelt-py").version,
        "py_gdelt.__version__": py_gdelt.__version__,
    }
    for source, actual in versions.items():
        if actual != version:
            message = f"{source} reports {actual}, expected {version} from pyproject.toml"
            raise ValueError(message)
    if tag is not None and tag != f"gdelt-py-v{version}":
        message = f"Expected tag gdelt-py-v{version}, got {tag!r}"
        raise ValueError(message)
    return version


def main() -> None:
    """Run from the checkout root with a clean wheel installation and dist/."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", nargs="?")
    version = check_versions(Path.cwd(), parser.parse_args().tag)
    installed = distribution("gdelt-py").locate_file("py_gdelt/__init__.py")
    if not isinstance(installed, Path) or Path(py_gdelt.__file__).resolve() != installed.resolve():
        message = "Expected an installed wheel, imported py_gdelt from the source tree"
        raise ValueError(message)

    (sdist,) = Path("dist").glob("*.tar.gz")
    with tarfile.open(sdist) as archive:
        info = archive.extractfile(f"gdelt_py-{version}/PKG-INFO")
        if info is None:
            message = "Missing sdist PKG-INFO"
            raise ValueError(message)
        metadata = BytesHeaderParser().parse(info)
    if metadata["Name"] != "gdelt-py" or metadata["Version"] != version:
        message = f"Expected gdelt-py {version} in {sdist} metadata"
        raise ValueError(message)


if __name__ == "__main__":
    main()
