import os
import json
import click
from dotenv import load_dotenv

from pipeline import run_pipeline


@click.command()
@click.argument("input_csv", type=click.Path(exists=True))
@click.option(
    "--output",
    "output_path",
    type=click.Path(),
    default="output.json",
    help="Path to write JSON output (default: output.json)",
)
@click.option(
    "--use-final-model",
    is_flag=True,
    default=False,
    help="Use the final (Sonnet) model instead of the dev (Haiku) model.",
)
def main(input_csv: str, output_path: str, use_final_model: bool) -> None:
    """
    CLI entrypoint.

    Example:
        python run.py candidates.csv --output output.json
        python run.py candidates.csv --use-final-model
    """
    load_dotenv()

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set. Please configure your .env file.")

    dev_model = os.getenv("ANTHROPIC_MODEL_DEV", "claude-3-5-haiku-20241022")
    final_model = os.getenv("ANTHROPIC_MODEL_FINAL", "claude-3-5-sonnet-20241022")

    model_name = final_model if use_final_model else dev_model

    click.echo(f"Using model: {model_name}")
    click.echo(f"Reading candidates from: {input_csv}")

    result = run_pipeline(
        input_csv_path=input_csv,
        model_name=model_name,
        api_key=api_key,
    )

    # Ensure the top-level structure is {"candidates": [...]}
    if not isinstance(result, dict) or "candidates" not in result:
        raise RuntimeError("Pipeline did not return a dict with a 'candidates' key.")

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    click.echo(f"Wrote output to: {output_path}")
    click.echo("Done.")


if __name__ == "__main__":
    main()
