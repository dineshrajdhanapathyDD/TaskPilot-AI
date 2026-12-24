import os
from pathlib import Path

from sarvamai import SarvamAI


def load_env(path: str = ".env") -> None:
    """Load KEY=VALUE pairs from a .env file into os.environ, without overriding existing vars."""
    env_file = Path(__file__).resolve().parent / path
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main() -> None:
    load_env()
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise SystemExit("SARVAM_API_KEY is not set. Add it to .env first.")

    client = SarvamAI(api_subscription_key=api_key)

    response = client.chat.completions(
        model="sarvam-105b-conversations",
        messages=[{"role": "user", "content": "Say hello in one short sentence."}],
    )

    print(response.choices[0].message.content)


if __name__ == "__main__":
    main()
