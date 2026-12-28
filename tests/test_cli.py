import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from binday import cli
from binday.config import REQUIRED

FIXTURES = Path(__file__).parent / "fixtures"
ARN = "arn:aws:lambda:eu-west-2:123456789012:function:binday"
SKILL_ID = "amzn1.ask.skill.test"
SKILL_PACKAGE = Path(__file__).parent.parent / "skill-package"
STEPS = [
    ("sam", "build"),
    ("aws", "ssm", "put-parameter"),
    ("sam", "deploy", "--profile"),
    ("aws", "cloudformation", "describe-stacks"),
    ("npx", "ask-cli", "deploy"),
]
SYNC = STEPS[1]


class FakeCommands:
    """Stands in for subprocess.run, so that nothing real is ever called."""

    def __init__(self):
        self.calls = []
        self.errors = {}
        self.arn = f"{ARN}\n"

    def __call__(self, command, **options):
        self.calls.append((command, options))
        if error := self.errors.get(command[:3]):
            raise error
        return subprocess.CompletedProcess(command, 0, stdout=self.arn)

    @property
    def steps(self):
        return [command[:3] for command, _ in self.calls]


@pytest.fixture
def commands(monkeypatch):
    fake = FakeCommands()
    monkeypatch.setattr(subprocess, "run", fake)
    return fake


@pytest.fixture
def project(monkeypatch, tmp_path):
    shutil.copytree(SKILL_PACKAGE, tmp_path / "skill-package")
    link_skill(tmp_path, SKILL_ID)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def link_skill(folder, skill_id):
    states = folder / ".ask/ask-states.json"
    states.parent.mkdir(exist_ok=True)
    states.write_text(json.dumps({"profiles": {"default": {"skillId": skill_id}}}))


def write_env(folder, **extra):
    alexa = {"ALEXA_CLIENT_ID": "secret", "ALEXA_CLIENT_SECRET": "secret"}
    alexa["ALEXA_SKILL_ID"] = SKILL_ID
    values = dict.fromkeys(REQUIRED, "secret") | alexa | extra
    lines = [f"{key}='{value}'" for key, value in values.items()]
    (folder / ".env").write_text("\n".join(lines), "utf-8")


def run_cli(monkeypatch, *arguments):
    monkeypatch.setattr(sys, "argv", ["binday", *arguments])
    cli.main()


def test_sync_config_never_uses_the_default_aws_profile(commands):
    env = dict.fromkeys(REQUIRED, "secret") | {"BIN_NAMES": "", "LAMBDA_ARN": "arn"}

    cli.sync_config(env)

    [(command, options)] = commands.calls
    assert command[command.index("--profile") + 1] == "binday"
    assert "UPRN" in json.loads(options["input"])
    assert not any("secret" in argument for argument in command)


def test_deploy_runs_every_step_in_order(monkeypatch, commands, project):
    write_env(project, LAMBDA_ARN="out-of-date")

    run_cli(monkeypatch, "deploy")

    assert commands.steps == STEPS
    manifest = json.loads((project / "build/skill-package/skill.json").read_text())
    assert manifest["manifest"]["apis"]["custom"]["endpoint"] == {"uri": ARN}


def test_deploy_never_uses_the_default_aws_profile(monkeypatch, commands, project):
    write_env(project)

    run_cli(monkeypatch, "deploy")

    for command, _ in commands.calls:
        # These two don't sign in to AWS. samconfig.toml covers `sam build` anyway.
        if command not in [("sam", "build"), ("npx", "ask-cli", "deploy")]:
            assert command[command.index("--profile") + 1] == "binday"
        assert not any("secret" in argument for argument in command)


def test_deploy_passes_on_the_skill_id(monkeypatch, commands, project):
    write_env(project)

    run_cli(monkeypatch, "deploy")

    [command] = [command for command, _ in commands.calls if command[1] == "deploy"]
    assert f"SkillId={SKILL_ID}" in command


@pytest.mark.parametrize(
    "name", ["ALEXA_SKILL_ID", "ALEXA_CLIENT_ID", "ALEXA_CLIENT_SECRET"]
)
def test_deploy_needs_every_alexa_setting(monkeypatch, commands, project, name):
    write_env(project, **{name: ""})

    with pytest.raises(SystemExit, match=f"Missing settings: {name}"):
        run_cli(monkeypatch, "deploy")

    assert commands.steps == []


@pytest.mark.parametrize("linked", [None, "amzn1.ask.skill.other"])
def test_deploy_never_creates_a_second_skill(monkeypatch, commands, project, linked):
    write_env(project)
    link_skill(project, linked)
    if linked is None:
        shutil.rmtree(project / ".ask")

    with pytest.raises(SystemExit, match="isn't linked to the skill"):
        run_cli(monkeypatch, "deploy")

    assert commands.steps == []


@pytest.mark.parametrize("step", STEPS)
def test_deploy_stops_at_the_first_failure(monkeypatch, commands, project, step):
    write_env(project)
    commands.errors[step] = subprocess.CalledProcessError(1, step)
    name = " ".join(step).removesuffix(" --profile")

    with pytest.raises(SystemExit, match=f"`{name}` failed"):
        run_cli(monkeypatch, "deploy")

    assert commands.steps == STEPS[: STEPS.index(step) + 1]


@pytest.mark.parametrize("output", ["", "None\n"])
def test_deploy_stops_without_a_function_arn(monkeypatch, commands, project, output):
    write_env(project)
    commands.arn = output

    with pytest.raises(SystemExit, match="no FunctionArn output"):
        run_cli(monkeypatch, "deploy")

    assert commands.steps == STEPS[:-1]


def test_says_which_command_is_missing(monkeypatch, commands, project):
    write_env(project)
    commands.errors[SYNC] = FileNotFoundError()

    with pytest.raises(SystemExit, match="`aws` command isn't installed"):
        run_cli(monkeypatch, "sync-config")


def test_failed_aws_commands_suggest_signing_in(monkeypatch, commands, project):
    write_env(project)
    commands.errors[SYNC] = subprocess.CalledProcessError(255, "aws")

    with pytest.raises(SystemExit, match="aws login --profile binday-admin"):
        run_cli(monkeypatch, "sync-config")


def test_says_when_there_is_no_env_file(monkeypatch, project):
    with pytest.raises(SystemExit, match="Copy .env.example to .env"):
        run_cli(monkeypatch)


def test_names_the_env_file_to_fix(monkeypatch, project):
    write_env(project, BIN_NAMES="{oops")

    with pytest.raises(SystemExit) as stopped:
        run_cli(monkeypatch)

    assert "BIN_NAMES must be JSON" in str(stopped.value)
    assert str(project / ".env") in str(stopped.value)


def test_commands_work_without_boto3():
    # It's only installed for development, and on Lambda.
    check = "import sys; sys.modules['boto3'] = None; import binday.cli"
    subprocess.run([sys.executable, "-c", check], check=True)


def show_recording(monkeypatch, response, on):
    settings = FIXTURES / "council.env"
    options = ["--response", str(response), "--settings", str(settings), "--on", on]
    monkeypatch.setattr("sys.argv", ["binday", "show", *options])
    cli.main()


def test_shows_a_saved_council_response(monkeypatch, capsys):
    show_recording(monkeypatch, FIXTURES / "council-response.json", "2027-01-01")
    assert capsys.readouterr().out.splitlines() == [
        "Next collection: Monday, 04 January 2027",
        " - Green Bin",
        " - Blue Bin",
        " - Black Bin",
    ]


def test_explains_an_unreadable_response(monkeypatch, tmp_path):
    with pytest.raises(SystemExit, match="Could not read the saved response"):
        show_recording(monkeypatch, tmp_path / "missing.json", "2027-01-01")


def test_never_shows_a_partial_collection_from_an_old_response(monkeypatch):
    # The other bins went on the 4th, so their dates after that are unknown.
    with pytest.raises(SystemExit, match="no date from 2027-01-05 onwards for: Garden"):
        show_recording(monkeypatch, FIXTURES / "council-response.json", "2027-01-05")


def test_names_the_settings_file_to_fix(monkeypatch, project):
    write_env(project)
    (project / "other.env").write_text("BIN_NAMES=[]")

    with pytest.raises(SystemExit, match="Fix this in other.env"):
        run_cli(monkeypatch, "show", "--settings", "other.env")


def test_sample_explains_a_failed_command(monkeypatch, commands, project):
    commands.errors["aws", "lambda", "invoke"] = FileNotFoundError()

    with pytest.raises(SystemExit, match="`aws` command isn't installed"):
        run_cli(monkeypatch, "sample", "off")
