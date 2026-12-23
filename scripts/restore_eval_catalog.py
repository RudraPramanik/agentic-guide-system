"""Restore a committed eval catalog into the current database.

Usage:
  python scripts/restore_eval_catalog.py --destination darjeeling

Inserts the destination and places from evals/catalog/<destination>.json.
Safe to re-run: existing ids are updated in place.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from uuid import UUID

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.core.database.session import AsyncSessionLocal, dispose_engine  # noqa: E402


async def restore(destination: str) -> int:
    path = ROOT / "evals" / "catalog" / f"{destination}.json"
    if not path.is_file():
        print(f"missing catalog: {path}", file=sys.stderr)
        return 1
    payload = json.loads(path.read_text(encoding="utf-8"))
    dest = payload["destination"]
    places = payload["places"]
    dest_id = UUID(str(dest["id"]))

    async with AsyncSessionLocal() as session:
        await session.execute(
            text(
                """
                INSERT INTO destinations (
                    id, name, country, display_name, osm_place_id, lat, lng,
                    media, area_name, area_wikidata,
                    place_count, enriched_count, indexed_count
                ) VALUES (
                    :id, :name, :country, :display_name, :osm_place_id, :lat, :lng,
                    CAST(:media AS jsonb), :area_name, :area_wikidata,
                    :place_count, :enriched_count, 0
                )
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name,
                    country = EXCLUDED.country,
                    display_name = EXCLUDED.display_name,
                    osm_place_id = EXCLUDED.osm_place_id,
                    lat = EXCLUDED.lat,
                    lng = EXCLUDED.lng,
                    media = EXCLUDED.media,
                    area_name = EXCLUDED.area_name,
                    area_wikidata = EXCLUDED.area_wikidata,
                    place_count = EXCLUDED.place_count,
                    enriched_count = EXCLUDED.enriched_count
                """
            ),
            {
                "id": str(dest_id),
                "name": dest["name"],
                "country": dest["country"],
                "display_name": dest["display_name"],
                "osm_place_id": dest.get("osm_place_id"),
                "lat": dest["lat"],
                "lng": dest["lng"],
                "media": json.dumps(dest.get("media")),
                "area_name": dest.get("area_name"),
                "area_wikidata": dest.get("area_wikidata"),
                "place_count": len(places),
                "enriched_count": sum(1 for place in places if place.get("summary")),
            },
        )
        for place in places:
            await session.execute(
                text(
                    """
                    INSERT INTO places (
                        id, osm_id, name, category, tags, enriched_tags, summary, media,
                        location, destination_id
                    ) VALUES (
                        :id, :osm_id, :name, :category,
                        CAST(:tags AS jsonb), CAST(:enriched_tags AS jsonb),
                        :summary, CAST(:media AS jsonb),
                        ST_SetSRID(ST_GeomFromText(:location_wkt), 4326),
                        :destination_id
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        osm_id = EXCLUDED.osm_id,
                        name = EXCLUDED.name,
                        category = EXCLUDED.category,
                        tags = EXCLUDED.tags,
                        enriched_tags = EXCLUDED.enriched_tags,
                        summary = EXCLUDED.summary,
                        media = EXCLUDED.media,
                        location = EXCLUDED.location,
                        destination_id = EXCLUDED.destination_id,
                        deleted_at = NULL
                    """
                ),
                {
                    "id": place["id"],
                    "osm_id": place["osm_id"],
                    "name": place["name"],
                    "category": place["category"],
                    "tags": json.dumps(place.get("tags") or {}),
                    "enriched_tags": json.dumps(place.get("enriched_tags") or []),
                    "summary": place.get("summary"),
                    "media": json.dumps(place.get("media")),
                    "location_wkt": place["location_wkt"],
                    "destination_id": str(dest_id),
                },
            )
        await session.commit()

    print(f"restored {len(places)} places for {dest['name']} (id={dest_id})")
    return 0


async def _main(destination: str) -> int:
    try:
        return await restore(destination)
    finally:
        await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser(description="Restore a committed eval catalog.")
    parser.add_argument("--destination", required=True)
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_main(args.destination)))


if __name__ == "__main__":
    main()
