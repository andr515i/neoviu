import click

from ...core.config import AppConfig

EXAMPLES = """
\b
\b\bExamples:
  # check tools, services and every provider
  nviu doctor
\b
  # check one provider with another show
  nviu doctor --provider animex --title "Death Note"
"""

DEFAULT_TITLE = "So I'm a Spider, So What?"


@click.command(
    help=(
        "Check that nviu can play: the external tools it uses, the services "
        "behind history and auto-skip, and each provider from search through "
        "loading real video. Exits non-zero when a provider or required tool "
        "is broken."
    ),
    short_help="Check what works and what doesn't",
    epilog=EXAMPLES,
)
@click.option(
    "--provider",
    "providers",
    multiple=True,
    help="Provider to check (repeatable). Default: all of them.",
)
@click.option(
    "--title", "-t", default=DEFAULT_TITLE, show_default=True, help="Show to look up."
)
@click.option(
    "--providers-only", is_flag=True, help="Skip the tool and service checks."
)
@click.pass_obj
def doctor(
    config: AppConfig, providers: tuple[str, ...], title: str, providers_only: bool
):
    from ...libs.provider.anime.provider import create_provider
    from ...libs.provider.anime.types import ProviderName
    from ..utils.doctor import Check, check_provider, check_services, check_tools

    try:
        names = [ProviderName(p.strip().lower()) for p in providers] or list(
            ProviderName
        )
    except ValueError as e:
        valid = ", ".join(p.value for p in ProviderName)
        raise click.BadParameter(f"{e}. Choose from: {valid}.", param_hint="--provider")

    def line(check: Check) -> None:
        mark = (
            click.style("ok  ", fg="green")
            if check.ok
            else click.style("FAIL", fg="red")
            if check.required
            else click.style("warn", fg="yellow")
        )
        took = f" ({check.seconds:.1f}s)" if check.seconds >= 0.05 else ""
        click.echo(f"  {mark} {check.name:<9} {check.detail}{took}")

    broken = False
    if not providers_only:
        click.secho("Tools", bold=True)
        for check in check_tools():
            line(check)
            broken |= check.required and not check.ok
        click.secho("Services", bold=True)
        for check in check_services():
            line(check)

    working = []
    for name in names:
        marker = " (default)" if name == config.general.provider else ""
        click.secho(f"Provider {name.value}{marker}", bold=True)
        report = check_provider(
            name, title, create_provider, config.stream.translation_type
        )
        for check in report.steps:
            line(check)
        if report.ok:
            working.append(name.value)
        else:
            broken = True

    click.echo()
    if working:
        click.echo(f"Working providers: {', '.join(working)}")
    else:
        click.secho("No provider can play right now.", fg="red")
    default = config.general.provider
    if default in names and default.value not in working and working:
        click.echo(
            f"Your default, {config.general.provider.value}, is failing; "
            "nviu will fall back to the next working one in fallback_providers."
        )
    raise SystemExit(1 if broken else 0)
