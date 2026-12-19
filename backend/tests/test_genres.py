"""genre_dict: tags as the music sites and taggers write them, filed under one name each."""
from app.genre_dict import names


def test_split_and_named():
    assert names("R&B, POP") == ["R&B", "Pop"]
    assert names("발라드, 댄스/팝") == ["Ballad", "Dance"]
    assert names("팝 > 발라드 (Ballad), 팝 > 댄스 팝 (Dance Pop)") == ["Ballad", "Dance"]
    assert names("Rap / Hip-hop") == ["Hip-Hop"]  # one genre with a "/" in its name
    assert names("Pop / Hip-Hop / R&B") == ["Pop", "Hip-Hop", "R&B"]
    assert names("발라드(Ballad)") == ["Ballad"]
    assert names("\ufeff랩/힙합 > 힙합 (Hip-Hop)") == ["Hip-Hop"]
    assert names("Heavy Metal; Hard Rock") == ["Metal", "Rock"]


def test_what_is_left_out():
    assert names("K-Pop") == []  # where a song is from, not a genre
    assert names("가요 / 발라드") == ["Ballad"]
    assert names("Other") == [] and names("TOP 100") == [] and names("kpop.321.cn") == []
    assert names("Rap / Hip-hop / by:someone") == ["Hip-Hop"]
    assert names("Sound Clip") == ["Sound Clip"]


def test_ost_not_first_and_unknown_kept():
    assert names("Drama, Ballad") == ["Ballad", "OST"]
    assert names("OST") == ["OST"]
    assert names("Bossa Lounge Trip") == ["Bossa Lounge Trip"]
    assert names("Cello Suite", {"Cello Suite": "Classical"}) == ["Classical"]
