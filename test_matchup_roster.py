from types import SimpleNamespace

import pytest

import matchup


def read_roster(team_one, team_two, choices, phase="InProgress"):
    responses = {
        "/lol-gameflow/v1/session": {
            "phase": phase,
            "gameData": {
                "gameId": 71,
                "queue": {"id": 2400, "numPlayersPerTeam": 5},
                "teamOne": team_one,
                "teamTwo": team_two,
                "playerChampionSelections": choices,
            },
        },
        "/lol-champ-select/v1/session": {"myTeam": team_two, "theirTeam": team_one},
        "/lol-summoner/v1/current-summoner": {"puuid": "p6"},
    }
    core = SimpleNamespace(
        find_lcu=lambda: (1234, "test"),
        lcu_get=lambda _port, _token, path, **kwargs: responses[path],
    )
    return matchup.read_from_lcu(core)


@pytest.fixture
def choices():
    return [{"puuid": f"p{i}", "championId": i, "spell1Id": 4, "spell2Id": 6} for i in range(1, 11)]


def test_missing_enemy_is_recovered_when_only_that_side_has_an_open_slot(choices):
    result = read_roster(choices[:4], choices[5:], choices)
    assert len(result.my_team) == 5
    assert len(result.their_team) == 5
    assert result.their_team[-1]["puuid"] == "p5"
    assert result.their_team[-1]["championId"] == 5
    assert result.their_team[-1]["spell2Id"] == 6
    assert len(result.all_puuids) == 10


def test_missing_self_is_restored_before_deciding_which_team_is_ours(choices):
    result = read_roster(choices[:5], choices[6:], choices)
    assert len(result.my_team) == len(result.their_team) == 5
    assert result.my_team[-1]["puuid"] == result.me_puuid == "p6"
    assert {player["puuid"] for player in result.their_team} == {"p1", "p2", "p3", "p4", "p5"}
    assert len(result.all_puuids) == 10


def test_roster_keys_distinguish_new_players_in_same_game(choices):
    partial = read_roster(choices[:4], choices[5:], [])
    complete = read_roster(choices[:5], choices[5:], choices)
    reordered = read_roster(choices[:5], choices[5:][::-1], choices)
    assert partial.game_id == complete.game_id
    assert partial.roster_key != complete.roster_key
    assert reordered.roster_key == complete.roster_key


def test_does_not_assign_missing_players_when_both_sides_have_open_slots(choices):
    result = read_roster(choices[:4], choices[5:9], choices)
    assert len(result.my_team) == len(result.their_team) == 4


def test_does_not_backfill_from_selection_while_still_in_champ_select(choices):
    result = read_roster(choices[:4], choices[5:], choices, phase="ChampSelect")
    assert len(result.their_team) == 4


def test_lineup_key_changes_when_a_hero_is_swapped(choices):
    """同样的 10 个人，换了英雄 —— roster_key 不变，lineup_key 必须变。"""
    before = read_roster(choices[:5], choices[5:], choices)
    swapped = [dict(c) for c in choices]
    swapped[0]["championId"], swapped[1]["championId"] = 42, 901
    after = read_roster(swapped[:5], swapped[5:], swapped)

    assert before.roster_key == after.roster_key
    assert before.lineup_key != after.lineup_key


def test_lineup_key_ignores_team_order(choices):
    complete = read_roster(choices[:5], choices[5:], choices)
    reordered = read_roster(choices[:5], choices[5:][::-1], choices)
    assert reordered.lineup_key == complete.lineup_key


def test_my_player_never_falls_back_to_a_teammate(choices):
    """认不出「我」时必须返回 None，不能把队友当自己。"""
    result = read_roster(choices[:5], choices[5:], choices)
    assert result.my_player() is not None
    assert result.my_player()["puuid"] == "p6"

    result.me_puuid = None
    assert result.my_player() is None

    result.me_puuid = "not-in-this-match"
    assert result.my_player() is None


def test_champ_select_resolves_me_by_cell_id_when_puuid_is_missing():
    """选人阶段 myTeam 只给 cellId 时，也要能定位到我自己。"""
    responses = {
        "/lol-gameflow/v1/session": {"phase": "ChampSelect"},
        "/lol-champ-select/v1/session": {
            "localPlayerCellId": 2,
            "myTeam": [
                {"cellId": 1, "championId": 42, "summonerName": "队友"},
                {"cellId": 2, "championId": 901, "summonerName": "我"},
            ],
        },
        "/lol-summoner/v1/current-summoner": {"puuid": "me"},
    }
    core = SimpleNamespace(
        find_lcu=lambda: (1234, "test"), lcu_get=lambda _p, _t, path, **kw: responses[path],
    )
    result = matchup.read_from_lcu(core)
    mine = result.my_player()
    assert mine is not None
    assert mine["championId"] == 901
    assert result.me_puuid == "me"


def test_champ_select_does_not_mistake_a_teammate_for_me_while_hovering():
    """我还没锁英雄时会被过滤掉，但绝不能因此把队友的英雄认成我的。"""
    responses = {
        "/lol-gameflow/v1/session": {"phase": "ChampSelect"},
        "/lol-champ-select/v1/session": {
            "localPlayerCellId": 2,
            "myTeam": [
                {"cellId": 1, "championId": 42, "summonerName": "队友"},
                {"cellId": 2, "championId": 0, "summonerName": "我"},
            ],
        },
        "/lol-summoner/v1/current-summoner": {"puuid": "me"},
    }
    core = SimpleNamespace(
        find_lcu=lambda: (1234, "test"), lcu_get=lambda _p, _t, path, **kw: responses[path],
    )
    result = matchup.read_from_lcu(core)
    assert result.my_player() is None
    assert all(p["championId"] for p in result.my_team)
