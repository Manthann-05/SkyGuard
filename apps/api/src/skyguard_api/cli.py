"""Local operator commands for provisioning and revoking station ingest keys."""

import argparse
import asyncio
from uuid import UUID

from skyguard_api.config import get_settings
from skyguard_api.db.session import get_session_factory
from skyguard_api.repositories.api_keys import ApiKeyRepository
from skyguard_api.repositories.telemetry import TelemetryRepository
from skyguard_api.services.api_keys import ApiKeyService


async def _run(args: argparse.Namespace) -> None:
    async with get_session_factory()() as session:
        service = ApiKeyService(
            ApiKeyRepository(session),
            TelemetryRepository(session),
            get_settings().api_key_pepper,
        )
        if args.command == "provision-key":
            issued = await service.provision_station_key(
                station_id=args.station_id,
                name=args.name,
            )
            print(f"API key ID: {issued.key_id}")
            print(f"Station: {issued.station_id}")
            print(f"API key (shown once): {issued.secret}")
            return

        station_id = await service.revoke_key(args.key_id)
        if station_id is None:
            raise LookupError(f"Active API key '{args.key_id}' not found.")
        print(f"Revoked API key {args.key_id} for station {station_id}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    provision = commands.add_parser("provision-key", help="Create a station-scoped ingest key.")
    provision.add_argument("--station-id", required=True)
    provision.add_argument("--name", required=True)
    revoke = commands.add_parser("revoke-key", help="Revoke an active API key by ID.")
    revoke.add_argument("--key-id", required=True, type=UUID)
    asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    main()
