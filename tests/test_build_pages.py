"""Tests for the RSS feed built by tools/build_pages.py."""

import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "build_pages", Path(__file__).resolve().parent.parent / "tools" / "build_pages.py"
)
build_pages = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_pages)


def _res(number, date, member, bioguide, committee, change="addition", chamber="house", congress=119):
    kind = "senate-resolution" if chamber == "senate" else "house-resolution"
    return {
        "congress": congress,
        "chamber": chamber,
        "change_type": change,
        "committee": committee,
        "system_code": None,
        "member_name": member,
        "bioguide_id": bioguide,
        "date": date,
        "source": "resolution",
        "source_ref": {
            "type": "resolution",
            "number": str(number),
            "congress_gov_url": f"https://www.congress.gov/bill/{congress}th-congress/{kind}/{number}",
        },
    }


def _letter(granule, date, member, bioguide, committee):
    return {
        "congress": 119,
        "chamber": "house",
        "change_type": "removal",
        "committee": committee,
        "system_code": None,
        "member_name": member,
        "bioguide_id": bioguide,
        "date": date,
        "source": "congressional_record",
        "source_ref": {
            "type": "congressional_record",
            "page": "H4221",
            "granule_id": granule,
            "url": f"https://www.govinfo.gov/app/details/{granule}",
        },
    }


MEMBERS = {
    "T000493": {"name": "Mark Tedford", "state": "OK", "party": "Republican"},
    "S001234": {"name": "Jefferson Shreve", "state": "IN", "party": "Republican"},
    "B001328": {"name": "Everton Blair Jr.", "state": "GA", "party": "Democrat"},
}


def _feed(events, limit=50):
    xml = build_pages._build_feed(events, MEMBERS, limit=limit)
    return ET.fromstring(xml)


def test_feed_groups_changes_by_source_newest_first():
    events = [
        _res(1544, "2026-09-16", "Mr. Blair", "B001328", "Committee on Financial Services"),
        _res(1680, "2026-12-01", "Mr. Tedford", "T000493", "Committee on Small Business"),
        _res(1680, "2026-12-01", "Mr. Tedford", "T000493", "Committee on Homeland Security"),
        _letter("CREC-2026-06-24-pt1-PgH4221-3", "2026-06-24", "Jefferson Shreve", "S001234",
                "Committee on Transportation and Infrastructure"),
    ]
    root = _feed(events)
    assert root.tag == "rss" and root.get("version") == "2.0"
    items = root.findall("./channel/item")
    assert [i.findtext("link") for i in items] == [
        "https://www.congress.gov/bill/119th-congress/house-resolution/1680",
        "https://www.congress.gov/bill/119th-congress/house-resolution/1544",
        "https://www.govinfo.gov/app/details/CREC-2026-06-24-pt1-PgH4221-3",
    ]
    first = items[0]
    assert first.findtext("title") == (
        "H.Res. 1680: Mark Tedford (R-OK) added to Homeland Security and Small Business"
    )
    assert first.findtext("pubDate").startswith("Tue, 01 Dec 2026")
    assert "Committee on Small Business" in first.findtext("description")
    assert items[2].findtext("title") == (
        "Cong. Rec. H4221: Jefferson Shreve (R-IN) left Transportation and Infrastructure"
    )
    # The channel's date is the newest change, not the build time, so an
    # unchanged dataset produces a byte-identical feed.
    assert root.findtext("./channel/lastBuildDate") == first.findtext("pubDate")


def test_feed_summarizes_large_slates_and_respects_limit():
    events = [
        _res(16, "2025-01-07", f"Mr. Member{i}", None, f"Committee on Thing {i % 3}", chamber="senate")
        for i in range(30)
    ] + [
        _res(n, f"2026-0{n}-01", "Mr. Blair", "B001328", "Committee on Financial Services")
        for n in range(1, 6)
    ]
    root = _feed(events, limit=3)
    items = root.findall("./channel/item")
    assert len(items) == 3
    assert [i.findtext("link").rsplit("/", 1)[-1] for i in items] == ["5", "4", "3"]

    root = _feed(events, limit=10)
    slate = root.findall("./channel/item")[-1]
    assert slate.findtext("title") == "S.Res. 16: 30 Senate committee changes (30 added)"


def test_feed_escapes_markup_in_names():
    events = [_res(9, "2026-01-05", "Mr. Smith", None, "Committee on Energy & <Commerce>")]
    xml = build_pages._build_feed(events, MEMBERS)
    root = ET.fromstring(xml)  # would raise on unescaped markup
    assert "Energy & <Commerce>" in root.findtext("./channel/item/title")


def test_feed_counts_committees_past_two():
    events = [
        _res(1381, "2026-06-24", "Mr. Gallagher", None, name)
        for name in ("Committee on Foreign Affairs", "Committee on Science, Space, and Technology",
                     "Committee on Transportation and Infrastructure")
    ]
    title = _feed(events).findtext("./channel/item/title")
    assert title == "H.Res. 1381: Mr. Gallagher added to 3 committees"
