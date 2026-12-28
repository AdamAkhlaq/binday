import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent
# Only the command line reads .env, so the Lambda function doesn't need this.
NOT_ON_LAMBDA = {"python-dotenv"}


def test_lambda_installs_the_versions_in_uv_lock():
    packages = {
        package["name"]: package
        for package in tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))["package"]
    }
    needed = {item["name"] for item in packages["binday"]["dependencies"]}
    expected = {
        f"{name}=={packages[name]['version']}" for name in needed - NOT_ON_LAMBDA
    }

    lines = (ROOT / "src/requirements.txt").read_text("utf-8").splitlines()
    actual = {line for line in lines if line and not line.startswith("#")}

    assert actual == expected, "Update src/requirements.txt to match uv.lock"
