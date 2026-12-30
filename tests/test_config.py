import pytest

from review_crew.config import ConfigError, Models, load_config
from review_crew.options import GET_DIFF, team_options
from review_crew.sub_agents import AGENTS


def write(folder, text):
    (folder / ".review-crew.toml").write_text(text)
    return folder


def test_defaults_without_a_file(tmp_path):
    config = load_config(tmp_path)
    assert (config.budget_usd, config.ignore, config.models.lead) == (0.60, [], "haiku")


def test_settings_reach_the_options(tmp_path):
    config = load_config(
        write(tmp_path, 'budget_usd = 0.2\nignore = ["migrations/"]\n[models]\nquality_reviewer = "sonnet"\n')
    )
    options = team_options(tmp_path, config=config)
    assert options.max_budget_usd == 0.2
    assert options.agents["quality_reviewer"].model == "sonnet"
    assert options.agents["test_reviewer"].model == "haiku"
    assert "Read(migrations/**)" in options.disallowed_tools
    assert GET_DIFF not in options.allowed_tools


@pytest.mark.parametrize(
    "text",
    ["budget = 1", "budget_usd = 0", "[models]\nleader = 'haiku'", 'ignore = ["../other"]', 'ignore = ["."]', "x ="],
)
def test_wrong_files_are_refused(tmp_path, text):
    with pytest.raises(ConfigError, match=r"\.review-crew\.toml"):
        load_config(write(tmp_path, text))


def test_every_agent_has_a_model():
    assert set(Models.model_fields) == {"lead", "verifier", *AGENTS}
