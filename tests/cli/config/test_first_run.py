from viu_media.cli.config.loader import ConfigLoader


def test_first_run_without_a_terminal_writes_defaults(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)

    def no_prompt(*args, **kwargs):
        raise AssertionError("prompted without a terminal")

    monkeypatch.setattr("InquirerPy.inquirer.select", no_prompt)
    path = tmp_path / "config.toml"
    config = ConfigLoader(path).load()
    assert path.exists()
    assert config.general.provider.value == "hianime"
