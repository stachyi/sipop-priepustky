import base64

from django.core.management import call_command


def _b64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def test_generate_vapid_writes_keys_into_env_file(tmp_path, capsys):
    env = tmp_path / ".env"
    env.write_text("DEBUG=True\nVAPID_PUBLIC_KEY=\nVAPID_PRIVATE_KEY=\n", encoding="utf-8")

    call_command("generate_vapid", env_file=str(env))

    values = dict(line.split("=", 1) for line in env.read_text(encoding="utf-8").splitlines())
    assert values["DEBUG"] == "True"
    assert len(_b64(values["VAPID_PUBLIC_KEY"])) == 65  # nekomprimovany bod P-256
    assert len(_b64(values["VAPID_PRIVATE_KEY"])) == 32
    # sukromny kluc sa nikdy nevypise
    assert values["VAPID_PRIVATE_KEY"] not in capsys.readouterr().out


def test_generate_vapid_does_not_overwrite_existing_keys(tmp_path):
    env = tmp_path / ".env"
    env.write_text("VAPID_PUBLIC_KEY=abc\nVAPID_PRIVATE_KEY=def\n", encoding="utf-8")
    call_command("generate_vapid", env_file=str(env))
    assert "VAPID_PRIVATE_KEY=def" in env.read_text(encoding="utf-8")
