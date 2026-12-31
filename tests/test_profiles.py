"""Unit tests for YAML profile validation, loading, and schema verification."""

from pathlib import Path
from app.profiles.schema import SiteProfile
from app.profiles.loader import ProfileLoader


def test_load_and_validate_sample_forum_profile():
    loader = ProfileLoader()
    profiles = loader.load_all_profiles()
    assert "SampleForum" in profiles

    profile = profiles["SampleForum"]
    assert "example-forum.org" in profile.domains
    assert profile.authentication.required is True
    assert profile.authentication.username_field == "login_username"
    assert profile.authentication.password_field == "login_password"
    assert profile.listing.topic_link_selector.css is not None
    assert profile.topic.title_selector.css is not None


def test_find_by_domain():
    loader = ProfileLoader()
    profile = loader.find_by_domain("example-forum.org")
    assert profile is not None
    assert profile.name == "SampleForum"

    # Subdomain match
    profile_sub = loader.find_by_domain("sub.example-forum.org")
    assert profile_sub is not None
    assert profile_sub.name == "SampleForum"

    # Unknown domain
    profile_unknown = loader.find_by_domain("nonexistent-site-12345.org")
    assert profile_unknown is None


def test_sample_forum_tracker_search_extraction():
    loader = ProfileLoader()
    profile = loader.find_by_domain("example-forum.org")
    assert profile is not None

    from app.adapters.generic import GenericProfileAdapter
    from scrapling import Selector

    mock_html = """
    <html>
      <body>
        <table id="tor-tbl" class="forumline tablesorter">
          <tr class="tCenter">
            <td class="row4"><a class="med tLink bold" href="viewtopic.php?t=2028680"><b>[Pack] Studio - Sample Video (2024) 1080p</b></a></td>
            <td class="row4 small nowrap" style="padding: 1px 3px 2px;"><u>2083318778</u><p>1.94&nbsp;GB</p></td>
          </tr>
          <tr class="tCenter">
            <td class="row4"><a class="med tLink bold" href="viewtopic.php?t=2028681">Another Release (720p)</a></td>
            <td class="row4 small nowrap"><u>524288000</u><p>500&nbsp;MB</p></td>
          </tr>
        </table>
        <div class="bottom_info"><a class="pg" href="tracker.php?f=1875&start=50">2</a></div>
      </body>
    </html>
    """
    sel = Selector(mock_html)
    adapter = GenericProfileAdapter(profile)
    topics, next_page = adapter.extract_listing(sel, "https://example-forum.org/forum/tracker.php?f=1875&nm=SAMPLE")

    assert len(topics) == 2
    assert topics[0]["external_id"] == "2028680"
    assert "1080p" in topics[0]["title"]
    assert topics[0]["torrent_size_text"] == "1.94 GB"
    assert topics[0]["video_quality"] == "1080p"
    assert topics[0]["resolution_height"] == 1080

    assert topics[1]["external_id"] == "2028681"
    assert topics[1]["torrent_size_text"] == "500 MB"
    assert topics[1]["video_quality"] == "720p"
    assert topics[1]["resolution_height"] == 720

    assert next_page is not None
    assert "start=50" in next_page

