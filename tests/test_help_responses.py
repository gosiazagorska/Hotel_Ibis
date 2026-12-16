import pytest
from sqlalchemy import create_engine

from hotel_ibis.hotel_ibis import User, answer, build_parser


@pytest.mark.parametrize(
    ("user", "expected_suggestion", "includes_admin_help"),
    [
        (User("anna"), "- how much is room 101", False),
        (User("admin", is_admin=True), "- show all reservations", True),
    ],
)
def test_unrecognized_request_points_to_help(
    user: User, expected_suggestion: str, includes_admin_help: bool
) -> None:
    engine = create_engine("sqlite:///:memory:")
    try:
        parser = build_parser()
        response = answer(engine, parser, user, "please do something")
        help_response = answer(engine, parser, user, "help")
    finally:
        engine.dispose()

    assert response == (
        "I don't understand your request. Type 'help' to see available commands."
    )
    assert "Available commands:" not in response
    assert expected_suggestion in help_response
    assert ("Administrator commands:" in help_response) is includes_admin_help
