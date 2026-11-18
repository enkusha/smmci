"""Single-video source links are recognised; channel links are not."""
import pytest

from app.services.source_resolver import extract_video_id, is_video_url

VID = "QUl-d_pQ20w"


@pytest.mark.parametrize("url", [
    f"https://www.youtube.com/watch?v={VID}",
    f"youtube.com/watch?feature=share&v={VID}&t=10",
    f"https://youtu.be/{VID}?si=abc",
    f"https://m.youtube.com/watch?v={VID}",
    f"https://music.youtube.com/watch?v={VID}",
    f"https://www.youtube.com/shorts/{VID}",
    f"https://www.youtube.com/live/{VID}",
    f"https://www.youtube.com/embed/{VID}",
])
def test_video_links(url):
    assert extract_video_id(url) == VID
    assert is_video_url(url)


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/@ahavarecords5426",
    "https://www.youtube.com/channel/UCmYf_blQF8c1cjCqyyQnv_w",
    "https://www.youtube.com/c/SomeName",
    "https://www.youtube.com/user/LegacyName",
    f"https://notyoutube.com/watch?v={VID}",
    "",
])
def test_non_video_links(url):
    assert extract_video_id(url) is None


def test_source_create_keeps_channel_defaults():
    from app.models.workspace_schemas import SourceCreate
    src = SourceCreate(channel_url=f"https://youtu.be/{VID}")
    assert src.max_videos_per_run == 5 and src.max_comments_per_video == 50
    assert "max_comments_per_video" not in src.model_fields_set
