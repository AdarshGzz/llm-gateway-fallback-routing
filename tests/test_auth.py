import os
import asyncio

from fastapi import HTTPException

from app.core.auth import get_authenticated_team

from dotenv import load_dotenv

load_dotenv()

def test_missing_key():
    try:
        get_authenticated_team(api_key=None)
    except HTTPException as error:
        assert error.status_code == 401
        print("Test 1: Missing API key rejected: PASS")
    else:
        raise AssertionError("Expected HTTP 401")


def test_invalid_key():
    try:
        get_authenticated_team(api_key="invalid-test-key")
    except HTTPException as error:
        assert error.status_code == 401
        print("Test 2: Invalid API key rejected: PASS")
    else:
        raise AssertionError("Expected HTTP 401")


def test_team_alpha():
    key = os.getenv("TEAM_ALPHA_API_KEY")

    assert key, "TEAM_ALPHA_API_KEY is missing"

    team = get_authenticated_team(api_key=key)

    assert team.team_id == "team_alpha"
    assert team.rate_limit == 20

    print("Test 3: Team Alpha authentication: PASS")


def test_team_beta():
    key = os.getenv("TEAM_BETA_API_KEY")

    assert key, "TEAM_BETA_API_KEY is missing"

    team = get_authenticated_team(api_key=key)

    assert team.team_id == "team_beta"
    assert team.rate_limit == 50

    print("Test 4: Team Beta authentication: PASS")


def main():
    test_missing_key()
    test_invalid_key()
    test_team_alpha()
    test_team_beta()

    print("\nAll authentication tests passed!")


if __name__ == "__main__":
    main()